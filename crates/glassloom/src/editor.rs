//! Shared field and document editing in UTF-8 with UTF-16 platform ranges.
use gpui::{
    Bounds, ElementInputHandler, Entity, EntityInputHandler, FocusHandle, Pixels, Point,
    ShapedLine, SharedString, WindowAppearance, canvas, fill, point, prelude::*, px, rgb, rgba,
    size,
};
use std::{cell::RefCell, ops::Range, rc::Rc};
use unicode_segmentation::UnicodeSegmentation;

#[cfg(any(gpui_accesskit, target_os = "windows", target_os = "macos", test))]
mod access_rows;
#[cfg(gpui_accesskit)]
mod accessibility;
mod commands;
pub(crate) mod contact;
mod document;
mod format;
#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
pub(crate) mod mac;
pub(crate) use commands::EditCommand;
pub(crate) use document::Document;
pub use document::GlassTextEditorMetrics;
use format::Formats;
pub use format::{GlassTextAttributes, GlassTextFormattingCommand, GlassTextSpan};
mod history;
mod input;
mod ligature;
mod snapshot;
mod utf16;
mod visual;
mod words;
pub use snapshot::{GlassTextDocument, GlassTextDocumentError};
use visual::{Segments, TextLine};
#[cfg(any(gpui_accesskit, target_os = "windows", test))]
mod text_units;
#[cfg(all(target_os = "windows", not(gpui_accesskit)))]
pub(crate) mod windows_text;

// Belongs to the control so replacing a value or opening a document
// leaves the host's focus and placeholder treatment intact.
pub(crate) struct InputAppearance {
    pub(crate) prompt: SharedString,
    pub(crate) placeholder_color: Option<gpui::Hsla>,
    pub(crate) focus_ring: bool,
}

impl InputAppearance {
    pub(crate) fn new(prompt: impl Into<SharedString>) -> Self {
        Self {
            prompt: prompt.into(),
            placeholder_color: None,
            focus_ring: true,
        }
    }
}

macro_rules! input_appearance {
    () => {
        /// Set the empty field's prompt color, including its alpha. Entered
        /// text, selection, the caret and accessibility labels are unaffected.
        pub fn placeholder_color(mut self, color: impl Into<gpui::Hsla>) -> Self {
            self.appearance.placeholder_color = Some(color.into());
            self
        }

        /// Update the prompt color without replacing the edit. Pass `None`
        /// to restore the default for the current appearance.
        pub fn set_placeholder_color(&mut self, color: Option<gpui::Hsla>, cx: &mut Context<Self>) {
            if self.appearance.placeholder_color != color {
                self.appearance.placeholder_color = color;
                cx.notify();
            }
        }

        /// Show the built-in focus ring (default). Disable it only when a
        /// containing view draws a visible focus indicator for this control.
        pub fn focus_ring(mut self, enabled: bool) -> Self {
            self.appearance.focus_ring = enabled;
            self
        }

        /// Change ring visibility without moving focus or hiding the caret.
        pub fn set_focus_ring(&mut self, enabled: bool, cx: &mut Context<Self>) {
            if self.appearance.focus_ring != enabled {
                self.appearance.focus_ring = enabled;
                cx.notify();
            }
        }
    };
}
pub(crate) use input_appearance;

#[derive(Default)]
pub(crate) struct Editor {
    history: Option<history::History>,
    pub(crate) document: Option<Document>,
    pub(crate) ink: Option<gpui::Rgba>,
    pub(crate) formats: Formats,
    #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
    windows_text: Rc<RefCell<Option<windows_text::FieldText>>>,
    pub(crate) text: String,
    pub(crate) anchor: usize,
    pub(crate) head: usize,
    // A logical offset where the writing direction changes can have two
    // visual positions. Keep the edge reached by a pointer or arrow key.
    pub(crate) caret_end: Option<usize>,
    pub(crate) marked: Option<Box<Composition>>,
}

// Keep only the text displaced by an active input method. Preedit updates
// must not consume undo slots, discard redo, or lose the original formatting.
pub(crate) struct Composition {
    range: Range<usize>,
    hide_cursor: bool,
    removed: String,
    before: Formats,
    anchor: usize,
    head: usize,
    caret_end: Option<usize>,
}

impl Editor {
    #[cfg(any(gpui_accesskit, target_os = "windows"))]
    pub(crate) fn apply_selection(&mut self, text: &str, anchor: usize, head: usize) -> bool {
        if self.marked.is_some() || text != self.text {
            return false;
        }
        self.break_group();
        self.caret_end = None;
        self.anchor = anchor;
        self.head = head;
        true
    }

    pub(crate) fn selection(&self) -> Range<usize> {
        self.head.min(self.anchor)..self.head.max(self.anchor)
    }
    pub(crate) fn resolve_range(&self, range: Range<usize>) -> (Range<usize>, Range<usize>) {
        utf16::resolve(&self.text, range)
    }
    pub(crate) fn bytes(&self, range: Range<usize>) -> Range<usize> {
        self.resolve_range(range).0
    }
    pub(crate) fn units(&self, range: Range<usize>) -> Range<usize> {
        utf16::units(&self.text, range)
    }
    pub(crate) fn len_utf16(&self) -> usize {
        utf16::len(&self.text)
    }
    #[cfg(not(gpui_accesskit))]
    pub(crate) fn first_rect_range(&self, range: Range<usize>) -> Range<usize> {
        let (bytes, mut actual) = self.resolve_range(range);
        if let Some(doc) = &self.document {
            let first = doc.first_rect_range(&self.text, bytes.clone());
            if first.end < bytes.end {
                actual.end = actual.start + utf16::len(&self.text[first]);
            }
        }
        actual
    }
    pub(crate) fn trailing_edge(&self) -> Option<usize> {
        (self.head > self.anchor || (self.head == self.anchor && self.caret_end == Some(self.head)))
            .then_some(self.head)
    }
    pub(crate) fn select(&mut self, range: Range<usize>) {
        self.caret_end = None;
        self.break_group();
        self.anchor = range.start;
        self.head = range.end;
    }
    pub(crate) fn replace(
        &mut self,
        range: Option<Range<usize>>,
        value: &str,
        marking: bool,
        relative: Option<Range<usize>>,
    ) {
        self.replace_styled(range, value, marking, relative, None);
    }
    fn cursor_visible(&self) -> bool {
        self.marked.as_ref().is_none_or(|mark| !mark.hide_cursor)
    }

    #[cfg(gpui_accesskit)]
    pub(crate) fn hidden_preedit(&mut self, text: &str) {
        self.replace(None, text, true, None);
        if let Some(mark) = &mut self.marked {
            mark.hide_cursor = true;
        }
    }

    pub(crate) fn marked_range(&self) -> Option<Range<usize>> {
        self.marked.as_ref().map(|mark| mark.range.clone())
    }

    fn cancel_mark(&mut self) {
        if let Some(mark) = self.marked.take() {
            self.text.replace_range(mark.range, &mark.removed);
            self.formats = mark.before;
            self.anchor = mark.anchor;
            self.head = mark.head;
            self.caret_end = mark.caret_end;
        }
    }

    pub(crate) fn unmark(&mut self) {
        self.break_group();
        let Some(mark) = self.marked.take() else {
            return;
        };
        let value = &self.text[mark.range.clone()];
        if value == mark.removed {
            self.formats = mark.before;
        } else if let Some(history) = &mut self.history {
            history.record(
                mark.range.start,
                &mark.removed,
                value,
                mark.before,
                self.formats.clone(),
            );
            history.stop();
        }
    }

    fn replace_styled(
        &mut self,
        range: Option<Range<usize>>,
        value: &str,
        marking: bool,
        relative: Option<Range<usize>>,
        formats: Option<Formats>,
    ) {
        // XIM clears preedit on Escape. A second clear with no active
        // composition must not delete the selection we just restored.
        if marking && value.is_empty() && range.is_none() {
            self.cancel_mark();
            return;
        }
        let explicit = range.is_some();
        let target = range
            .map(|r| self.bytes(r))
            .or_else(|| self.marked_range())
            .unwrap_or_else(|| self.selection());
        if self.marked.as_ref().is_some_and(|m| m.range != target) {
            self.unmark();
        }
        // GPUI's Wayland DeleteText sends the exact marked range with
        // an empty replacement. A normal deletion outside it still edits.
        if value.is_empty()
            && self.marked.is_some()
            && (marking || (cfg!(gpui_accesskit) && explicit))
        {
            self.cancel_mark();
            return;
        }
        if explicit || marking {
            self.break_group();
        }
        if marking && !value.is_empty() && self.marked.is_none() {
            self.marked = Some(Box::new(Composition {
                range: target.clone(),
                hide_cursor: false,
                removed: self.text[target.clone()].to_owned(),
                before: self.formats.clone(),
                anchor: self.anchor,
                head: self.head,
                caret_end: self.caret_end,
            }));
        }
        self.caret_end = None;
        let value = input::normalize(value, self.document.is_some());
        let start = target.start;
        let end = start + value.len();
        if self.text[target.clone()] != value {
            let next = formats.unwrap_or_else(|| {
                self.formats
                    .replacing(&self.text, std::iter::once(target.clone()), value.len())
            });
            if self.marked.is_none()
                && let Some(history) = &mut self.history
            {
                history.record(
                    start,
                    &self.text[target.clone()],
                    &value,
                    self.formats.clone(),
                    next.clone(),
                );
            }
            self.formats = next;
            self.text.replace_range(target, &value);
        } else if let Some(next) = formats
            && self.formats != next
        {
            // Pasting the same letters with different attributes is an edit.
            if let Some(history) = &mut self.history {
                history.format(target.clone(), self.formats.clone(), next.clone());
            }
            self.formats = next;
        }
        if let Some(mark) = &mut self.marked {
            mark.range = start..end;
            mark.hide_cursor = false;
            if !marking {
                self.unmark();
            }
        }
        let selection = match relative {
            Some(r) => {
                let bytes = utf16::resolve(&value, r).0;
                start + bytes.start..start + bytes.end
            }
            None => end..end,
        };
        self.anchor = selection.start;
        self.head = selection.end;
    }
    /// Option on Mac and Ctrl on the other desktops. Move backward to a
    /// word start or forward to a word end, preserving a Shift anchor.
    pub(crate) fn word_key(&mut self, key: &str, mods: &gpui::Modifiers, masked: bool) -> bool {
        let word = if cfg!(target_os = "macos") {
            mods.alt && !mods.control
        } else {
            mods.control && !mods.alt
        };
        if !word || mods.platform || !matches!(key, "left" | "right" | "backspace" | "delete") {
            return false;
        }
        self.caret_end = None;
        self.word(
            matches!(key, "right" | "delete"),
            mods.shift,
            matches!(key, "backspace" | "delete"),
            masked,
        );
        true
    }
    fn word(&mut self, right: bool, extend: bool, delete: bool, masked: bool) {
        if !delete {
            self.break_group();
        }
        if !delete || self.selection().is_empty() {
            // Masked navigation must never reveal internal word boundaries.
            self.head = match (right, masked) {
                (true, true) => self.text.len(),
                (false, true) => 0,
                (true, false) => words::next(&self.text, self.head),
                (false, false) => words::previous(&self.text, self.head),
            };
        }
        if delete {
            self.replace(None, "", false, None);
        } else if !extend {
            self.anchor = self.head;
        }
    }
    pub(crate) fn pointer(&mut self, index: usize, clicks: usize, extend: bool, masked: bool) {
        self.break_group();
        if clicks >= 3 && self.document.is_some() {
            let start = self.text[..index].rfind('\n').map_or(0, |i| i + 1);
            let end = self.text[index..]
                .find('\n')
                .map_or(self.text.len(), |i| index + i + 1);
            self.select(start..end);
        } else if clicks >= 3 || (clicks == 2 && masked) {
            self.select(0..self.text.len());
        } else if clicks == 2 {
            if let Some(segment) = words::segment(&self.text, index) {
                self.select(segment);
            }
        } else {
            if !extend {
                self.anchor = index;
            }
            self.head = index;
        }
    }

    pub(crate) fn delete(&mut self, right: bool) {
        if self.selection().is_empty() {
            self.move_head(right, true);
        }
        self.replace(None, "", false, None);
    }

    // Keep text modification, Shift selection and word movement in logical
    // order. Never consult stale geometry after an edit or use the prompt.
    pub(crate) fn visual_step(&mut self, layout: &Layout, right: bool) -> bool {
        let movement = if let Some(doc) = &self.document {
            doc.arrow(self, right)
        } else {
            let painted = layout.borrow();
            let Some(Line::Text(line)) = painted.as_ref().map(|p| &p.line) else {
                return false;
            };
            if !line.has_visual_order() || line.text.as_ref() != self.text.as_str() {
                return false;
            }
            let trailing = self.trailing_edge().is_some();
            Some(
                line.arrow(self.selection(), trailing, right)
                    .unwrap_or((self.head, trailing)),
            )
        };
        let Some((byte, trailing)) = movement else {
            return false;
        };
        self.select(byte..byte);
        self.caret_end = trailing.then_some(byte);
        true
    }

    pub(crate) fn step(&mut self, right: bool, extend: bool) {
        self.caret_end = None;
        self.break_group();
        self.move_head(right, extend);
    }

    fn move_head(&mut self, right: bool, extend: bool) {
        let range = self.selection();
        self.head = if !range.is_empty() && !extend {
            if right { range.end } else { range.start }
        } else if right {
            self.head
                + self.text[self.head..]
                    .graphemes(true)
                    .next()
                    .map_or(0, str::len)
        } else {
            self.text[..self.head]
                .grapheme_indices(true)
                .next_back()
                .map_or(0, |(i, _)| i)
        };
        if !extend {
            self.anchor = self.head;
        }
    }
}

pub(crate) type Layout = Rc<RefCell<Option<PaintedLine>>>;

pub(crate) struct PaintedLine {
    viewport: Bounds<Pixels>,
    head: usize,
    pub(crate) bounds: Bounds<Pixels>,
    pub(crate) line: Line,
    candidate: Option<(Bounds<Pixels>, f32)>,
}

impl PaintedLine {
    pub(crate) fn input_bounds(
        &mut self,
        text: &str,
        r: Range<usize>,
        viewport: Bounds<Pixels>,
        trailing: Option<usize>,
    ) -> Option<Bounds<Pixels>> {
        // A synchronous preedit query can precede the new frame. Retry
        // after layout even if the next anchor has the same coordinates.
        if cfg!(gpui_accesskit)
            && !text.is_empty()
            && let Line::Text(line) = &self.line
            && line.text.as_ref() != text
        {
            self.candidate = None;
            return None;
        }
        self.line
            .input_bounds(self.bounds.origin, viewport, r, trailing)
    }

    fn offset(&self) -> Pixels {
        self.viewport.left() - self.bounds.left()
    }

    fn position(&mut self, offset: Pixels, head: usize) {
        self.bounds.origin.x = self.viewport.left() - offset;
        self.head = head;
    }
}

// Match the regular SwiftUI field only when GPUI fell back to DejaVu Sans.
// Shape at the adjusted size so selection, hit testing and input-method
// bounds all use the same advances. Leave application fonts alone.
#[cfg(any(target_os = "linux", test))]
fn linux_size(font: &gpui::Font, resolved: impl FnOnce() -> Option<gpui::Font>) -> Pixels {
    if *font == gpui::font(".SystemUIFont")
        && resolved().is_some_and(|f| f.family.as_ref() == "DejaVu Sans")
    {
        px(12.)
    } else {
        px(13.)
    }
}

// SwiftUI's regular SecureField places 5.5 pt dots on 8 pt centers.
// Never send the secret to shaping, font fallback, or the glyph cache.
const ADVANCE: f32 = 8.;
pub(crate) enum Line {
    Text(TextLine),
    Mask(usize),
}
impl Line {
    fn scroll_limit(&self, width: Pixels) -> Pixels {
        let extent = match self {
            Self::Text(line) => line.width,
            Self::Mask(count) => px(*count as f32 * ADVANCE),
        };
        (extent - width + px(2.)).max(px(0.))
    }

    fn scroll_offset(
        &self,
        previous: &Layout,
        head: usize,
        width: Pixels,
        trailing: bool,
    ) -> Pixels {
        let caret = self.edge(head, trailing);
        let trailing = (caret - width + px(2.)).max(px(0.));
        let old = previous.borrow();
        if let Some(old) = old.as_ref()
            && let (Self::Text(before), Self::Text(now)) = (&old.line, self)
            && before.text == now.text
            && before.width == now.width
        {
            let offset = old.offset().clamp(px(0.), self.scroll_limit(width));
            // The drag clock owns sub-character motion. Re-aligning with
            // every snapped byte would accelerate scrolling through wide glyphs.
            if old.head == head && old.viewport.size.width == width {
                return offset;
            }
            return offset.max(trailing).min(caret);
        }
        trailing
    }

    pub(crate) fn x_for_index(&self, index: usize) -> Pixels {
        match self {
            Self::Text(line) => line.x_for_index(index),
            Self::Mask(count) => px(index.min(*count) as f32 * ADVANCE),
        }
    }
    fn edge(&self, byte: usize, end: bool) -> Pixels {
        match self {
            Self::Text(line) => line.edge(byte, end),
            Self::Mask(_) => self.x_for_index(byte),
        }
    }
    fn segments(&self, range: Range<usize>, trailing: Option<usize>) -> Segments {
        match self {
            Self::Text(line) => {
                let end = trailing == Some(range.start);
                line.segments(range, end)
            }
            Self::Mask(_) => {
                Segments::Single(self.x_for_index(range.start)..self.x_for_index(range.end))
            }
        }
    }
    // The shaped line scrolls behind the clip. A candidate panel anchored
    // to a long marked range must stay beside the visible part of the edit.
    pub(crate) fn input_bounds(
        &self,
        origin: Point<Pixels>,
        viewport: Bounds<Pixels>,
        range: Range<usize>,
        trailing: Option<usize>,
    ) -> Option<Bounds<Pixels>> {
        if viewport.is_empty() {
            return None;
        }
        let span = self.segments(range, trailing).bounds();
        let a = origin.x + span.start;
        let b = origin.x + span.end;
        let caret = px(1.).min(viewport.size.width);
        let left = a.min(b).clamp(viewport.left(), viewport.right() - caret);
        let right = a.max(b).min(viewport.right());
        Some(Bounds::new(
            point(left, viewport.top()),
            size((right - left).max(caret), viewport.size.height),
        ))
    }
    fn closest_index_for_x(&self, x: Pixels) -> usize {
        match self {
            Self::Text(line) => line.closest_index_for_x(x),
            Self::Mask(count) => ((f32::from(x) / ADVANCE).round() as usize).min(*count),
        }
    }
}

impl Editor {
    fn display_index(&self, pos: usize, masked: bool) -> usize {
        if masked {
            self.text[..pos].graphemes(true).count()
        } else {
            pos
        }
    }
    pub(crate) fn display_range(&self, r: Range<usize>, masked: bool) -> Range<usize> {
        self.display_index(r.start, masked)..self.display_index(r.end, masked)
    }
    pub(crate) fn index(&self, layout: &Layout, p: Point<Pixels>, masked: bool) -> Option<usize> {
        if let Some(doc) = &self.document {
            return doc.index(&self.text, p);
        }
        let layout = layout.borrow();
        let painted = layout.as_ref()?;
        let i = painted
            .line
            .closest_index_for_x(p.x - painted.bounds.left());
        // A previous layout can outlive a platform edit by one frame.
        Some(if masked {
            self.text
                .grapheme_indices(true)
                .nth(i)
                .map_or(self.text.len(), |(j, _)| j)
        } else {
            self.text
                .grapheme_indices(true)
                .find(|(j, _)| *j >= i)
                .map_or(self.text.len(), |(j, _)| j)
        })
    }

    pub(crate) fn line<T: EntityInputHandler>(
        &self,
        layout: &Layout,
        focus: &FocusHandle,
        appearance: &InputAppearance,
        masked: bool,
        active: bool,
        owner: Entity<T>,
    ) -> impl IntoElement + use<T> {
        let ink = self.ink;
        let layout = layout.clone();
        let focus_handle = focus.clone();
        let empty = self.text.is_empty();
        let placeholder_color = appearance.placeholder_color;
        let display: Option<SharedString> = if empty {
            Some(appearance.prompt.clone())
        } else if masked {
            None
        } else {
            Some(self.text.clone().into())
        };
        let count = self.display_index(self.text.len(), masked);
        let selection = self.display_range(self.selection(), masked);
        let head = self.display_index(self.head, masked);
        let trailing = self.trailing_edge();
        let marked = self.marked_range().map(|r| self.display_range(r, masked));
        let show_cursor = active && self.cursor_visible();
        let preparing = layout.clone();
        #[cfg(gpui_accesskit)]
        let candidate_start = marked.as_ref().map_or(head, |r| r.start);
        canvas(
            move |bounds, w, _| {
                let night = matches!(
                    w.appearance(),
                    WindowAppearance::Dark | WindowAppearance::VibrantDark
                );
                let text = ink.unwrap_or_else(|| rgba(if night { 0xffffffee } else { 0x000000dd }));
                let line = if let Some(display) = display {
                    let mut run = w.text_style().to_run(display.len());
                    run.color = if empty {
                        placeholder_color.unwrap_or_else(|| {
                            rgba(if night { 0xffffff90 } else { 0x00000080 }).into()
                        })
                    } else {
                        text.into()
                    };
                    let system = w.text_system();
                    #[cfg(target_os = "linux")]
                    let size = linux_size(&run.font, || {
                        system.get_font_for_id(system.resolve_font(&run.font))
                    });
                    #[cfg(not(target_os = "linux"))]
                    let size = px(13.);
                    Line::Text(TextLine::new(
                        system.shape_line(display, size, &[run], None),
                        system,
                    ))
                } else {
                    Line::Mask(count)
                };
                let scroll = if empty {
                    px(0.)
                } else {
                    line.scroll_offset(&preparing, head, bounds.size.width, trailing == Some(head))
                };
                let origin = bounds.origin - point(scroll, px(0.));
                let adjusted = Bounds::new(origin, bounds.size);
                // GPUI on Linux anchors a single-line composition at the start
                // of its mark. The other pinned backends use the selection head.
                #[cfg(gpui_accesskit)]
                let index = candidate_start;
                #[cfg(not(gpui_accesskit))]
                let index = head;
                let candidate = if active {
                    line.input_bounds(origin, bounds, index..index, trailing)
                        .map(|rect| (rect, w.scale_factor()))
                } else {
                    None
                };
                let previous = preparing.replace(Some(PaintedLine {
                    bounds: adjusted,
                    viewport: bounds,
                    head,
                    line,
                    candidate,
                }));
                let invalidate =
                    candidate.is_some() && previous.and_then(|p| p.candidate) != candidate;
                (night, text, invalidate)
            },
            move |bounds, (night, text, invalidate), w, cx| {
                let painted = layout.borrow();
                let Some(p) = painted.as_ref() else { return };
                let line = &p.line;
                let origin = p.bounds.origin;
                let scroll = p.offset();
                w.handle_input(&focus_handle, ElementInputHandler::new(bounds, owner), cx);
                let draw = |w: &mut gpui::Window, range, y, h, color: gpui::Rgba| {
                    for span in line.segments(range, trailing).spans() {
                        let quad = Bounds::new(
                            origin + point(span.start, px(y)),
                            size((span.end - span.start).max(px(1.5)), px(h)),
                        );
                        w.paint_quad(fill(quad, color));
                    }
                };
                if active && !selection.is_empty() {
                    draw(
                        w,
                        selection.clone(),
                        0.,
                        19.,
                        rgb(if night { 0x476288 } else { 0xbad6fb }),
                    );
                }
                match line {
                    Line::Text(line) => {
                        #[cfg(gpui_accesskit)]
                        let _ = line.paint(origin, px(19.), gpui::TextAlign::Left, None, w, cx);
                        #[cfg(not(gpui_accesskit))]
                        let _ = line.paint(origin, px(19.), w, cx);
                    }
                    Line::Mask(count) => {
                        let first = (f32::from(scroll) / ADVANCE).floor() as usize;
                        let visible = (f32::from(bounds.size.width) / ADVANCE).ceil() as usize + 1;
                        for i in first..(*count).min(first + visible) {
                            let dot = Bounds::new(
                                origin + point(px(i as f32 * ADVANCE + 1.25), px(6.75)),
                                size(px(5.5), px(5.5)),
                            );
                            w.paint_quad(fill(dot, text).corner_radii(px(2.75)));
                        }
                    }
                }
                if show_cursor && selection.is_empty() {
                    draw(w, selection, 2., 15., rgb(0x007aff));
                }
                if let Some(marked) = marked {
                    draw(w, marked, 18., 1., text);
                }
                drop(painted);
                if invalidate {
                    w.invalidate_character_coordinates();
                }
            },
        )
        .size_full()
        .into_any_element()
    }
}

// Both pinned GPUI versions require this foreign trait on the actual entity.
// Keeping the conversions together prevents secure and plain edits from drifting.
macro_rules! impl_input {
    ($ty:ty,$masked:expr) => {
        impl gpui::EntityInputHandler for $ty {
            fn text_for_range(
                &mut self,
                range: std::ops::Range<usize>,
                actual: &mut Option<std::ops::Range<usize>>,
                _: &mut Window,
                _: &mut Context<Self>,
            ) -> Option<String> {
                if $masked {
                    return None;
                }
                let (r, adjusted) = self.editor.resolve_range(range);
                *actual = Some(adjusted);
                Some(self.editor.text[r].to_string())
            }
            fn selected_text_range(
                &mut self,
                _: bool,
                _: &mut Window,
                _: &mut Context<Self>,
            ) -> Option<gpui::UTF16Selection> {
                Some(gpui::UTF16Selection {
                    range: self.editor.units(self.editor.selection()),
                    reversed: self.editor.head < self.editor.anchor,
                })
            }
            fn marked_text_range(
                &self,
                _: &mut Window,
                _: &mut Context<Self>,
            ) -> Option<std::ops::Range<usize>> {
                self.editor.marked_range().map(|r| self.editor.units(r))
            }
            fn unmark_text(&mut self, _: &mut Window, cx: &mut Context<Self>) {
                self.editor.unmark();
                self.refresh(cx);
            }
            fn replace_text_in_range(
                &mut self,
                range: Option<std::ops::Range<usize>>,
                text: &str,
                _: &mut Window,
                cx: &mut Context<Self>,
            ) {
                self.editor.replace(range, text, false, None);
                self.refresh(cx);
            }
            fn replace_and_mark_text_in_range(
                &mut self,
                range: Option<std::ops::Range<usize>>,
                text: &str,
                selection: Option<std::ops::Range<usize>>,
                _: &mut Window,
                cx: &mut Context<Self>,
            ) {
                self.editor.replace(range, text, true, selection);
                self.refresh(cx);
            }
            #[cfg(gpui_accesskit)]
            fn set_preedit_with_hidden_cursor(
                &mut self,
                text: &str,
                _: &mut Window,
                cx: &mut Context<Self>,
            ) {
                self.editor.hidden_preedit(text);
                self.refresh(cx);
            }
            #[cfg(not(gpui_accesskit))]
            fn first_rect_range(
                &mut self,
                range: std::ops::Range<usize>,
                _: &mut Context<Self>,
            ) -> std::ops::Range<usize> {
                self.editor.first_rect_range(range)
            }
            fn bounds_for_range(
                &mut self,
                range: std::ops::Range<usize>,
                viewport: gpui::Bounds<gpui::Pixels>,
                _: &mut Window,
                _: &mut Context<Self>,
            ) -> Option<gpui::Bounds<gpui::Pixels>> {
                let r = self.editor.bytes(range);
                let r = self.editor.display_range(r, $masked);
                if let Some(doc) = &self.editor.document {
                    return doc.input_bounds(
                        &self.editor.text,
                        r,
                        viewport,
                        self.editor.trailing_edge(),
                    );
                }
                self.layout.borrow_mut().as_mut()?.input_bounds(
                    &self.editor.text,
                    r,
                    viewport,
                    self.editor.trailing_edge(),
                )
            }
            fn character_index_for_point(
                &mut self,
                p: gpui::Point<gpui::Pixels>,
                _: &mut Window,
                _: &mut Context<Self>,
            ) -> Option<usize> {
                self.editor
                    .index(&self.layout, p, $masked)
                    .map(|i| self.editor.units(i..i).start)
            }

            #[cfg(gpui_accesskit)]
            fn text_length_utf16(
                &mut self,
                _: &mut Window,
                _: &mut Context<Self>,
            ) -> Option<usize> {
                Some(self.editor.len_utf16())
            }
            #[cfg(gpui_accesskit)]
            fn set_selected_text_range(
                &mut self,
                range: std::ops::Range<usize>,
                _: &mut Window,
                cx: &mut Context<Self>,
            ) {
                if self.editor.marked.is_none() {
                    self.editor.select(self.editor.bytes(range));
                    self.refresh(cx);
                }
            }
        }
    };
}
pub(crate) use impl_input;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn linux_typography_only_adjusts_the_measured_fallback() {
        let default = gpui::font(".SystemUIFont");
        let fallback = || Some(gpui::font("DejaVu Sans"));
        assert_eq!(linux_size(&default, fallback), px(12.));
        assert_eq!(linux_size(&default, || None), px(13.));
        assert_eq!(
            linux_size(&default, || Some(gpui::font("Noto Sans"))),
            px(13.)
        );
        assert_eq!(
            linux_size(&gpui::font("DejaVu Sans"), || unreachable!()),
            px(13.)
        );
    }

    #[test]
    fn utf16_offsets_round_trip_and_never_split_surrogates() {
        let mut e = Editor::default();
        e.replace(None, "a🌏水", false, None);
        assert_eq!(e.bytes(1..3), 1..5);
        assert_eq!(e.units(1..5), 1..3);
        assert_eq!(e.bytes(2..usize::MAX), 5..8);
        e.replace(Some(1..3), "b", false, None);
        assert_eq!(e.text, "ab水");
        assert_eq!(e.selection(), 2..2);
    }

    #[test]
    fn preedit_selection_does_not_carry_a_rounded_start_into_the_end() {
        let mut editor = Editor::default();
        editor.replace(None, "αβ", false, None);
        editor.replace(Some(1..1), "🌊駅", true, Some(1..2));
        assert_eq!(editor.text, "α🌊駅β");
        assert_eq!(editor.selection(), 6..6);
        assert_eq!(editor.units(editor.selection()), 3..3);
        editor.replace(None, "🌊駅", true, Some(1..usize::MAX));
        assert_eq!(&editor.text[editor.selection()], "駅");
        assert_eq!(editor.len_utf16(), 5);
        editor.cancel_mark();
        assert_eq!(editor.text, "αβ");
        assert_eq!(editor.units(editor.selection()), 2..2);
    }

    #[test]
    fn composition_replaces_only_marked_text_and_tracks_relative_selection() {
        let mut e = Editor::default();
        e.replace(None, "xy", false, None);
        e.replace(Some(1..1), "え", true, Some(1..1));
        assert_eq!(e.marked_range(), Some(1..4));
        e.replace(None, "🌏い", true, Some(2..3));
        assert_eq!(&e.text[e.selection()], "い");
        e.replace(None, "駅", false, None);
        assert_eq!(e.text, "x駅y");
        assert!(e.marked.is_none());
    }

    #[test]
    fn candidate_anchor_tracks_the_visible_part_of_a_scrolled_edit() {
        let line = Line::Mask(16);
        let viewport = Bounds::new(point(px(40.), px(9.)), size(px(34.), px(19.)));
        let origin = point(px(-56.), px(9.)); // first twelve cells have scrolled out
        let rect = |range| line.input_bounds(origin, viewport, range, None).unwrap();
        assert_eq!(rect(0..16).origin, viewport.origin);
        assert_eq!(rect(0..16).size.width, px(32.));
        assert_eq!(rect(2..2).left(), px(40.));
        assert_eq!(rect(16..16).left(), px(72.));
        let start = viewport.origin;
        let clipped = line.input_bounds(start, viewport, 12..16, None).unwrap();
        assert_eq!(clipped.right(), viewport.right());
        assert_eq!(clipped.size.width, px(1.));
        assert!(
            line.input_bounds(start, Bounds::default(), 0..0, None)
                .is_none()
        );
    }

    #[test]
    fn reverse_selection_and_single_line_replacement() {
        let mut e = Editor::default();
        e.replace(None, "low🌿", false, None);
        e.step(false, true);
        assert_eq!(&e.text[e.selection()], "🌿");
        e.replace(None, "\nland", false, None);
        assert_eq!(e.text, "low land");
        e.select(0..3);
        e.step(true, false);
        assert_eq!(e.selection(), 3..3);
    }

    #[test]
    fn one_mask_cell_per_grapheme_and_whole_cluster_deletion() {
        let mut e = Editor::default();
        e.replace(None, "e\u{301}👩‍💻a", false, None);
        e.step(false, false);
        e.step(false, true);
        assert_eq!(e.units(e.selection()), 2..7);
        assert_eq!(e.display_range(e.selection(), true), 1..2);
        e.replace(None, "", false, None);
        assert_eq!(e.text, "e\u{301}a");
        e.step(false, false);
        assert_eq!(e.selection(), 0..0);
        e.step(true, true);
        assert_eq!(e.units(e.selection()), 0..2);
    }

    #[test]
    fn mask_hit_testing_uses_the_same_advance_as_paint() {
        let line = Line::Mask(3);
        assert_eq!(line.closest_index_for_x(px(-2.)), 0);
        assert_eq!(line.closest_index_for_x(px(11.)), 1);
        assert_eq!(line.closest_index_for_x(px(13.)), 2);
        assert_eq!(line.closest_index_for_x(px(900.)), 3);
        assert_eq!(line.x_for_index(3), px(24.));
    }

    #[test]
    fn word_steps_include_separators_only_between_boundaries() {
        let mut e = Editor::default();
        e.replace(None, "lake lake", false, None);
        e.word(false, true, false, false);
        assert_eq!(e.selection(), 5..9);
        e.word(false, true, false, false);
        assert_eq!(e.selection(), 0..9);
        e.word(true, true, false, false);
        assert_eq!(e.selection(), 4..9);
        e.word(true, false, true, false);
        assert_eq!(e.text, "lake");
        e.word(false, false, true, false);
        assert!(e.text.is_empty());
    }

    #[test]
    fn field_word_keys_match_the_two_word_swiftui_trace() {
        let mut e = Editor::new(false);
        e.reset("lake lake");
        // From jump-back to delete-first in reference/interaction/fields.steps.
        for (key, shift, selection) in [
            ("left", false, 5..5),
            ("left", false, 0..0),
            ("right", false, 4..4),
            ("right", true, 4..9),
            ("left", true, 5..9),
            ("backspace", false, 5..5),
            ("backspace", false, 0..0),
        ] {
            let modifiers = gpui::Modifiers {
                alt: cfg!(target_os = "macos"),
                control: !cfg!(target_os = "macos"),
                shift,
                ..Default::default()
            };
            assert!(e.word_key(key, &modifiers, false));
            assert_eq!(e.selection(), selection);
            if shift {
                e.step(true, false);
                assert_eq!(e.selection(), 9..9);
            }
        }
        assert!(e.text.is_empty());
    }

    #[test]
    fn word_actions_preserve_the_anchor_history_and_mask() {
        let mut e = Editor {
            document: Some(Default::default()),
            ..Editor::new(false)
        };
        let text = "Notes in Paris.\nTour l’été au lac";
        e.reset(text);
        let start = text.find("l’été").unwrap();
        let end = start + "l’été".len();
        e.pointer(start + 1, 2, false, false);
        assert_eq!(e.selection(), start..end);
        e.word(false, true, false, false);
        assert_eq!((e.anchor, e.head), (start, start));
        e.word(true, false, true, false);
        assert_eq!(e.text, "Notes in Paris.\nTour  au lac");
        e.replay(false);
        assert_eq!(e.text, text);
        e.pointer(start + 1, 2, false, true);
        assert_eq!(e.selection(), 0..text.len());
    }

    #[test]
    fn word_editing_respects_utf8_and_does_not_leak_masked_boundaries() {
        let mut e = Editor::default();
        e.replace(None, "cafe\u{301}  l’été", false, None);
        e.word(false, false, true, false);
        assert_eq!(e.text, "cafe\u{301}  ");
        e.word(false, false, false, false);
        assert_eq!(e.head, 0);
        e.word(true, false, true, false);
        assert_eq!(e.text, "  ");
        e.replace(None, "two words", false, None);
        e.word(false, true, false, true);
        assert_eq!(e.head, 0);
        e.word(true, false, false, true);
        assert_eq!(e.head, e.text.len());
    }
}
