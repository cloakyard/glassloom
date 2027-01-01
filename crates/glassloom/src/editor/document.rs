//! One layout for painting, pointer selection, vertical travel and IME coordinates.
//! Rows have absolute UTF-8 offsets. A soft break has two visual positions for
//! one offset, a hard break owns a byte between the rows.
use super::visual::Column;
use super::*;
use gpui::{TextRun, Window};
mod wrap;

pub(super) const NEWLINE_WIDTH: Pixels = px(5.);

/// Layout shared by text shaping, caret movement, hit testing and input-method geometry.
/// Insets are measured from the outer field edge. Use the desktop preset for a
/// rectangular 14 pt editor, or the default for a padded glass writing surface.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassTextEditorMetrics {
    pub font_size: Pixels,
    pub line_height: Pixels,
    pub horizontal_inset: Pixels,
    pub vertical_inset: Pixels,
    pub scrollbar_width: Pixels,
}

impl Default for GlassTextEditorMetrics {
    fn default() -> Self {
        Self {
            font_size: px(14.),
            line_height: px(20.),
            horizontal_inset: px(11.),
            vertical_inset: px(8.),
            scrollbar_width: px(3.),
        }
    }
}

impl GlassTextEditorMetrics {
    /// Based on the 14 pt SwiftUI TextEditor in the Quill comparison on macOS 26.
    pub fn desktop() -> Self {
        Self {
            line_height: px(17.),
            horizontal_inset: px(5.),
            vertical_inset: px(0.),
            scrollbar_width: px(10.),
            ..Self::default()
        }
    }

    pub(crate) fn resolved(self, height: Pixels) -> Self {
        let finite = |n: Pixels, fallback| {
            if f32::from(n).is_finite() {
                n
            } else {
                px(fallback)
            }
        };
        let font_size = finite(self.font_size, 14.).clamp(px(1.), height);
        let line_height = finite(self.line_height, 20.).clamp(font_size, height);
        Self {
            font_size,
            line_height,
            horizontal_inset: finite(self.horizontal_inset, 11.).max(px(1.)),
            vertical_inset: finite(self.vertical_inset, 8.)
                .clamp(px(0.), (height - line_height) * 0.5),
            scrollbar_width: finite(self.scrollbar_width, 3.).clamp(px(0.), height),
        }
    }

    fn gutter(self) -> Pixels {
        self.scrollbar_width + px(3.)
    }
}

#[derive(Clone, Default)]
pub(crate) struct Document(Rc<RefCell<View>>);

#[derive(Clone, Copy)]
pub(super) struct Bookmark {
    offset: Pixels,
    upstream: Option<usize>,
    preferred: Option<(usize, Column)>,
}

struct Row {
    range: Range<usize>,
    line: TextLine,
}

impl Row {
    fn local(&self, index: usize) -> usize {
        index.clamp(self.range.start, self.range.end) - self.range.start
    }
    fn segments(&self, range: &Range<usize>, trailing: Option<usize>) -> Segments {
        self.line.segments(
            self.local(range.start)..self.local(range.end),
            trailing == Some(range.start),
        )
    }
    fn x(&self, index: usize) -> Pixels {
        self.line.x_for_index(self.local(index))
    }
    fn hit(&self, text: &str, x: Pixels) -> usize {
        let i = self.line.closest_index_for_x(x);
        let s = &text[self.range.clone()];
        self.range.start
            + s.grapheme_indices(true)
                .find(|(j, _)| *j >= i)
                .map_or(s.len(), |(j, _)| j)
    }
}

#[derive(Default)]
struct View {
    metrics: GlassTextEditorMetrics,
    text: SharedString,
    style: Option<TextRun>,
    #[cfg(target_os = "linux")]
    family: Option<(gpui::Font, gpui::FontId, SharedString)>,
    formats: Formats,
    rows: Vec<Row>,
    bounds: Bounds<Pixels>,
    offset: Pixels,
    head: usize,
    // End and Home must be able to land on either side of a soft break.
    upstream: Option<usize>,
    preferred: Option<(usize, Column)>,
    candidate: Option<(Bounds<Pixels>, f32)>,
    reveal: bool,
}

// On Linux a variable system face can resolve regular and bold to the
// same ID. A family name alone does not guarantee four paintable styles.
// Preserve explicit application fonts and choose before wrapping, so the
// first formatting action cannot change the family of the rest of the note.
#[cfg(any(target_os = "linux", test))]
fn document_family(
    font: &gpui::Font,
    resolved: SharedString,
    mut resolve: impl FnMut(&gpui::Font) -> gpui::FontId,
) -> SharedString {
    if font.family.as_ref() != ".SystemUIFont" {
        return font.family.clone();
    }
    let mut probe = font.clone();
    for family in [
        resolved.clone(),
        "Noto Sans".into(),
        "Nimbus Sans".into(),
        "DejaVu Sans".into(),
    ] {
        probe.family = family.clone();
        probe.style = gpui::FontStyle::Normal;
        probe.weight = gpui::FontWeight::NORMAL;
        let regular = resolve(&probe);
        probe.weight = gpui::FontWeight::BOLD;
        let bold = resolve(&probe);
        if regular == bold {
            continue;
        }
        probe.style = gpui::FontStyle::Italic;
        let both = resolve(&probe);
        probe.weight = gpui::FontWeight::NORMAL;
        let italic = resolve(&probe);
        if both != italic && ![regular, bold].contains(&italic) && ![regular, bold].contains(&both)
        {
            return family;
        }
    }
    resolved
}

impl View {
    fn row_at(&self, byte: usize) -> usize {
        let n = self
            .rows
            .partition_point(|line| line.range.start <= byte)
            .saturating_sub(1);
        if n > 0 && self.upstream == Some(byte) && self.rows[n - 1].range.end == byte {
            n - 1
        } else {
            n
        }
    }
    fn limit(&self) -> Pixels {
        (self.metrics.line_height * self.rows.len() as f32 - self.bounds.size.height).max(px(0.))
    }
    fn origin(&self, n: usize) -> Point<Pixels> {
        let space =
            (self.bounds.size.width - self.metrics.gutter() - self.rows[n].line.width).max(px(0.));
        let x = match self.formats.align {
            gpui::TextAlign::Left => px(0.),
            gpui::TextAlign::Center => space * 0.5,
            gpui::TextAlign::Right => space,
        };
        self.bounds.origin + point(x, self.metrics.line_height * n as f32 - self.offset)
    }
    fn cursor(
        &self,
        range: Range<usize>,
        viewport: Bounds<Pixels>,
        trailing: Option<usize>,
    ) -> Option<Bounds<Pixels>> {
        if self.rows.is_empty() || viewport.is_empty() {
            return None;
        }
        // Only a caret can sit on the previous side of a soft break.
        // A nonempty range starting there belongs to the following row.
        let n = if range.is_empty() {
            self.row_at(range.start)
        } else {
            self.rows
                .partition_point(|row| row.range.start <= range.start)
                .saturating_sub(1)
        };
        let row = &self.rows[n];
        let origin = self.origin(n);
        let h = self.metrics.line_height.min(viewport.size.height);
        let min = px(1.).min(viewport.size.width);
        let mut span = row.segments(&range, trailing).bounds();
        // A selected hard break occupies the same extra cell in paint,
        // accessibility and the input method's first rectangle.
        if range.end > row.range.end && self.text.as_bytes().get(row.range.end) == Some(&b'\n') {
            let edge = row.x(row.range.end);
            span.start = span.start.min(edge);
            span.end = span.end.max(edge + NEWLINE_WIDTH);
        }
        let x = (origin.x + span.start).clamp(viewport.left(), viewport.right() - min);
        let end = (origin.x + span.end).min(viewport.right());
        let y = origin.y.clamp(viewport.top(), viewport.bottom() - h);
        Some(Bounds::new(point(x, y), size((end - x).max(min), h)))
    }
    fn shape(&mut self, text: SharedString, style: TextRun, width: Pixels, w: &Window) {
        let system = w.text_system();
        let mut rows = Vec::new();
        let mut offset = 0;
        // Reuse GPUI's line-breaking opportunities, snapping them to grapheme
        // boundaries. Keep blank paragraphs, including a final empty line.
        for paragraph in text.split('\n') {
            let body = SharedString::from(paragraph.replace('\t', " "));

            if wrap::needs_logical_breaks(&body) {
                let mut shape = |range: Range<usize>, level| {
                    let mut runs = self
                        .formats
                        .runs(offset + range.start..offset + range.end, &style);
                    let part = &body[range];
                    let mark = wrap::direction_mark(part, level);
                    runs[0].len += mark.len();
                    let line = system.shape_line(
                        format!("{mark}{part}").into(),
                        self.metrics.font_size,
                        &runs,
                        None,
                    );
                    TextLine::row(line, mark.len(), level, system)
                };
                let full = shape(0..body.len(), None);
                wrap::paragraph(
                    full,
                    &body,
                    offset,
                    width.max(px(1.)),
                    &mut shape,
                    &mut rows,
                );
                offset += paragraph.len() + 1;
                continue;
            }

            let mut cuts = vec![0];
            if !body.is_empty()
                && let Ok(lines) = system.shape_text(
                    body.clone(),
                    self.metrics.font_size,
                    &self.formats.runs(offset..offset + body.len(), &style),
                    Some(width.max(px(1.))),
                    None,
                )
                && let Some(line) = lines.first()
            {
                let mut clusters = body.grapheme_indices(true).map(|(i, _)| i).peekable();
                for b in line.wrap_boundaries() {
                    let byte = line.unwrapped_layout.runs[b.run_ix].glyphs[b.glyph_ix].index;
                    while clusters.next_if(|&i| i < byte).is_some() {}
                    if let Some(&cut) = clusters.peek()
                        && cut > *cuts.last().unwrap()
                    {
                        cuts.push(cut);
                    }
                }
            }
            cuts.push(body.len());
            for pair in cuts.windows(2) {
                let part = &body[pair[0]..pair[1]];

                let line = system.shape_line(
                    part.to_owned().into(),
                    self.metrics.font_size,
                    &self
                        .formats
                        .runs(offset + pair[0]..offset + pair[1], &style),
                    None,
                );
                rows.push(Row {
                    range: offset + pair[0]..offset + pair[1],
                    line: TextLine::new(line, system),
                });
            }
            offset += paragraph.len() + 1;
        }
        self.rows = rows;
        self.style = Some(style);
        self.text = text;
        self.preferred = None;
        self.upstream = None;
    }
}

impl Document {
    #[cfg(any(gpui_accesskit, target_os = "windows", target_os = "macos", test))]
    pub(super) fn access_rows(
        &self,
        text: &str,
        mut visit: impl FnMut(super::access_rows::Row<'_>),
    ) {
        let v = self.0.borrow();
        if v.text.as_ref() != text || v.bounds.is_empty() {
            return;
        }
        for (n, row) in v.rows.iter().enumerate() {
            visit(super::access_rows::Row {
                bytes: row.range.clone(),
                line: &row.line,
                origin: v.origin(n),
                height: v.metrics.line_height,
                clip: v.bounds,
            });
        }
    }

    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    pub(super) fn caret_row(&self, byte: usize) -> usize {
        self.0.borrow().row_at(byte)
    }

    /// Return a real painted endpoint. The clamped IME cursor is unsuitable
    /// here because a selection can extend far past either viewport edge.
    pub(super) fn endpoint(&self, byte: usize, end: bool) -> Option<(Point<Pixels>, Pixels)> {
        let v = self.0.borrow();
        if v.rows.is_empty() || byte > v.text.len() {
            return None;
        }
        // At a soft wrap the selected text is on the preceding row for
        // the end handle, and on the following row for the start handle.
        let mut n = v
            .rows
            .partition_point(|r| r.range.start <= byte)
            .saturating_sub(1);
        if end && n > 0 && v.rows[n - 1].range.end == byte {
            n -= 1;
        }
        let origin = v.origin(n);
        let h = v.metrics.line_height;
        let top = origin.y.max(v.bounds.top());
        let bottom = (origin.y + h).min(v.bounds.bottom());
        let row = &v.rows[n];
        let x = origin.x + row.line.edge(row.local(byte), end);
        (bottom - top >= h * 0.5 && x >= v.bounds.left() && x <= v.bounds.right())
            .then_some((point(x, top), bottom - top))
    }

    pub(super) fn bookmark(&self) -> Bookmark {
        let v = self.0.borrow();
        Bookmark {
            offset: v.offset,
            upstream: v.upstream,
            preferred: v.preferred,
        }
    }

    pub(super) fn restore(&self, bookmark: Bookmark, head: usize) {
        let mut v = self.0.borrow_mut();
        v.offset = bookmark.offset.min(v.limit());
        v.upstream = bookmark.upstream;
        v.preferred = bookmark.preferred;
        v.head = head;
        v.reveal = false;
    }

    /// Scroll speed in logical points per second. One band per edge, with
    /// a neutral area even in an editor only one line tall.
    pub(super) fn edge_speed(&self, at: Point<Pixels>) -> f32 {
        let v = self.0.borrow();
        contact::edge_speed(
            at.y - v.bounds.top(),
            v.bounds.size.height,
            v.offset,
            v.limit(),
            v.metrics.line_height * 0.75,
            f32::from(v.metrics.line_height) * 14.,
        )
    }

    pub(super) fn drag_index(&self, text: &str, mut at: Point<Pixels>) -> Option<usize> {
        let bounds = self.0.borrow().bounds;
        if bounds.is_empty() {
            return None;
        }
        // Project a finger outside the field onto the last visible pixel.
        // Otherwise a single off-screen motion could skip dozens of rows.
        at.y = at.y.clamp(
            bounds.top(),
            bounds.bottom() - px(1.).min(bounds.size.height),
        );
        self.pointer(text, at)
    }

    pub(super) fn track_head(&self, head: usize) {
        // A drag already controls the viewport. Automatic caret reveal
        // would jump by a whole row on crossing a partially visible line.
        let mut v = self.0.borrow_mut();
        v.head = head;
        v.reveal = false;
    }

    pub(super) fn nearer_trailing(&self, index: usize, x: Pixels) -> bool {
        let v = self.0.borrow();
        let n = v.row_at(index);
        let row = &v.rows[n];
        row.line
            .nearer_trailing(row.local(index), x - v.origin(n).x)
    }
    #[cfg(not(gpui_accesskit))]
    pub(crate) fn first_rect_range(&self, text: &str, mut range: Range<usize>) -> Range<usize> {
        let view = self.0.borrow();
        if !range.is_empty() && view.text.as_ref() == text {
            // Nonempty ranges always start downstream of a soft break.
            // Include a terminating newline so the next query makes progress.
            let next = view
                .rows
                .partition_point(|row| row.range.start <= range.start);
            if let Some(row) = view.rows.get(next) {
                range.end = range.end.min(row.range.start);
            }
        }
        range
    }

    pub(crate) fn input_bounds(
        &self,
        text: &str,
        r: Range<usize>,
        viewport: Bounds<Pixels>,
        trailing: Option<usize>,
    ) -> Option<Bounds<Pixels>> {
        let mut view = self.0.borrow_mut();
        // XIM and Wayland can query before layout. If another update
        // overtook the pending frame, retry with the newly shaped rows.
        if cfg!(gpui_accesskit) && view.text.as_ref() != text {
            view.candidate = None;
            return None;
        }
        view.cursor(r, viewport, trailing)
    }
    pub(crate) fn index(&self, text: &str, p: Point<Pixels>) -> Option<usize> {
        let v = self.0.borrow();
        if v.rows.is_empty() || v.text.as_ref() != text {
            return None;
        }
        let y = f32::from(p.y - v.bounds.top() + v.offset) / f32::from(v.metrics.line_height);
        let n = (y.floor() as usize).min(v.rows.len() - 1);
        Some(v.rows[n].hit(text, p.x - v.origin(n).x))
    }
    pub(crate) fn pointer(&self, text: &str, p: Point<Pixels>) -> Option<usize> {
        let i = self.index(text, p)?;
        let mut v = self.0.borrow_mut();
        let n = ((f32::from(p.y - v.bounds.top() + v.offset) / f32::from(v.metrics.line_height))
            .floor() as usize)
            .min(v.rows.len() - 1);
        v.preferred = None;
        v.upstream =
            (v.rows[n].range.end == i && n + 1 < v.rows.len() && v.rows[n + 1].range.start == i)
                .then_some(i);
        v.reveal = true;
        Some(i)
    }
    pub(super) fn arrow(&self, editor: &Editor, right: bool) -> Option<(usize, bool)> {
        let mut v = self.0.borrow_mut();
        if v.rows.is_empty() || v.text.as_ref() != editor.text.as_str() {
            return None;
        }
        let n = v.row_at(editor.head);
        let row = &v.rows[n];
        let range = editor.selection();
        if range.start < row.range.start || range.end > row.range.end {
            return None;
        }
        let trailing = editor.trailing_edge().is_some();
        let local = row.local(range.start)..row.local(range.end);
        let movement = if row.line.has_visual_order() {
            row.line.arrow(local, trailing, right)
        } else if range.is_empty()
            && editor.head
                == if right {
                    row.range.end
                } else {
                    row.range.start
                }
        {
            // Even an ordinary LTR line can lead into a reversed run.
            None
        } else {
            return None;
        };
        let forward = right != row.line.base_rtl;
        let (target, byte, end) = if let Some((i, end)) = movement {
            (n, row.range.start + i, end)
        } else if let Some(target) = n.checked_add_signed(if forward { 1 } else { -1 })
            && let Some(next) = v.rows.get(target)
        {
            let (i, end) = next.line.boundary(forward);
            (target, next.range.start + i, end)
        } else {
            (n, editor.head, trailing)
        };
        v.upstream = (byte == v.rows[target].range.end).then_some(byte);
        v.reveal = true;
        v.preferred = None;
        Some((byte, end))
    }

    pub(crate) fn scroll(&self, delta: Pixels) -> bool {
        let mut v = self.0.borrow_mut();
        let offset = (v.offset - delta).clamp(px(0.), v.limit());
        let moved = offset != v.offset;
        v.offset = offset;
        moved
    }
    pub(crate) fn reveal(&self) {
        let mut v = self.0.borrow_mut();
        v.reveal = true;
        v.preferred = None;
        v.upstream = None;
    }
    pub(crate) fn navigate(&self, editor: &mut Editor, key: &str, extend: bool) {
        let mut v = self.0.borrow_mut();
        if v.rows.is_empty() || v.text.as_ref() != editor.text.as_str() {
            return;
        }
        let current = v.row_at(editor.head);
        let page = (f32::from(v.bounds.size.height) / f32::from(v.metrics.line_height))
            .floor()
            .max(1.) as usize;
        let n = match key {
            "up" => current.saturating_sub(1),
            "down" => current + 1,
            "pageup" => current.saturating_sub(page),
            "pagedown" => current + page,
            _ => current,
        }
        .min(v.rows.len() - 1);
        let (to, goal) = match key {
            "home" => (v.rows[n].range.start, None),
            "end" => (v.rows[n].range.end, None),
            _ => {
                let column = v
                    .preferred
                    .filter(|(head, _)| *head == editor.head)
                    .map_or_else(
                        || {
                            let row = &v.rows[current];
                            row.line.column(
                                row.local(editor.head),
                                editor.trailing_edge().is_some(),
                                v.origin(current).x,
                            )
                        },
                        |(_, column)| column,
                    );
                let index = if n == current {
                    if matches!(key, "up" | "pageup") {
                        0
                    } else {
                        editor.text.len()
                    }
                } else {
                    let row = &v.rows[n];
                    let origin = v.origin(n).x;
                    row.line.hit_column(column, origin).map_or_else(
                        || row.hit(&editor.text, column.x - origin),
                        |byte| row.range.start + byte,
                    )
                };
                (index, Some((index, column)))
            }
        };
        editor.caret_end = goal.and_then(|(_, column)| {
            let row = &v.rows[n];
            row.line
                .nearer_trailing(row.local(to), column.x - v.origin(n).x)
                .then_some(to)
        });
        v.upstream = (to == v.rows[n].range.end).then_some(to);
        v.preferred = goal;
        v.reveal = true;
        editor.break_group();
        editor.head = to;
        if !extend {
            editor.anchor = to;
        }
    }
    pub(crate) fn paint<T: EntityInputHandler>(
        &self,
        editor: &Editor,
        metrics: GlassTextEditorMetrics,
        focus: &FocusHandle,
        appearance: &super::InputAppearance,
        active: bool,
        owner: Entity<T>,
    ) -> impl IntoElement + use<T> {
        let state = self.0.clone();
        let preparing = state.clone();
        let handle = focus.clone();
        let text: SharedString = editor.text.clone().into();
        let hint = appearance.prompt.clone();
        let placeholder_color = appearance.placeholder_color;
        let selection = editor.selection();
        let marked = editor.marked_range();
        let show_cursor = active && editor.cursor_visible();
        let head = editor.head;
        let trailing = editor.trailing_edge();
        let ink = editor.ink;
        let formats = editor.formats.clone();
        canvas(
            // Synthetic accessibility children are requested between prepaint
            // and paint. Finalize wrapping and scroll exactly once for both.
            move |bounds, w, _| {
                if bounds.is_empty() {
                    return None;
                }
                let dark = matches!(
                    w.appearance(),
                    WindowAppearance::Dark | WindowAppearance::VibrantDark
                );
                let color = ink.unwrap_or_else(|| rgba(if dark { 0xffffffee } else { 0x000000dd }));
                let mut run = w.text_style().to_run(text.len());
                let mut v = preparing.borrow_mut();
                #[cfg(target_os = "linux")]
                {
                    let system = w.text_system();
                    let id = system.resolve_font(&run.font);
                    if let Some((cached, base, family)) = &v.family
                        && *cached == run.font
                        && *base == id
                    {
                        run.font.family = family.clone();
                    } else if let Some(resolved) = system.get_font_for_id(id) {
                        let family =
                            document_family(&run.font, resolved.family, |f| system.resolve_font(f));
                        v.family = Some((run.font.clone(), id, family.clone()));
                        run.font.family = family;
                    }
                }
                run.color = color.into();
                let reflow = v.metrics != metrics
                    || v.bounds.size.width != bounds.size.width
                    || v.text != text
                    || v.formats != formats
                    || v.style.as_ref() != Some(&run);
                if reflow {
                    v.formats = formats;
                    v.metrics = metrics;
                    v.shape(text, run.clone(), bounds.size.width - metrics.gutter(), w);
                }
                let reveal = reflow || v.reveal || v.head != head || v.bounds.size != bounds.size;
                v.bounds = bounds;
                v.head = head;
                v.reveal = false;
                let row = v.row_at(head);
                if reveal {
                    let top = metrics.line_height * row as f32;
                    v.offset = v
                        .offset
                        .max(top + metrics.line_height - bounds.size.height)
                        .min(top)
                        .clamp(px(0.), v.limit());
                }
                Some((run, color, dark, row))
            },
            move |bounds, prepared, w, cx| {
                w.handle_input(&handle, ElementInputHandler::new(bounds, owner), cx);
                let Some((mut run, color, dark, row)) = prepared else {
                    return;
                };
                let mut v = state.borrow_mut();
                if v.text.is_empty() && !hint.is_empty() {
                    run.len = hint.len();
                    if let Some(color) = placeholder_color {
                        run.color = color;
                    } else {
                        run.color.a *= 0.52;
                    }
                    let line = w
                        .text_system()
                        .shape_line(hint, metrics.font_size, &[run], None);
                    paint_row(&line, bounds.origin, metrics.line_height, w, cx);
                }
                let first =
                    (f32::from(v.offset) / f32::from(v.metrics.line_height)).floor() as usize;
                let count = (f32::from(bounds.size.height) / f32::from(v.metrics.line_height))
                    .ceil() as usize
                    + 1;
                for (n, r) in v.rows.iter().enumerate().skip(first).take(count) {
                    let origin = v.origin(n);
                    let height = f32::from(metrics.line_height);
                    let draw = |w: &mut Window,
                                range: &Range<usize>,
                                y: f32,
                                h: f32,
                                color: gpui::Rgba| {
                        let spans = r.segments(range, trailing);
                        for span in spans.spans() {
                            let quad = Bounds::new(
                                origin + point(span.start, px(y)),
                                size((span.end - span.start).max(px(1.5)), px(h)),
                            );
                            w.paint_quad(fill(quad, color));
                        }
                        if range.end > r.range.end
                            && v.text.as_bytes().get(r.range.end) == Some(&b'\n')
                        {
                            w.paint_quad(fill(
                                Bounds::new(
                                    origin + point(r.x(r.range.end), px(y)),
                                    size(NEWLINE_WIDTH, px(h)),
                                ),
                                color,
                            ));
                        }
                    };
                    let intersects = |range: &Range<usize>| {
                        !range.is_empty()
                            && range.start <= r.range.end
                            && range.end > r.range.start
                            && (range.start < r.range.end
                                || v.text.as_bytes().get(r.range.end) == Some(&b'\n'))
                    };
                    if intersects(&selection) {
                        let tint = match (active, dark) {
                            (true, false) => 0xbad6fb,
                            (true, true) => 0x476288,
                            (false, false) => 0xdadce0,
                            (false, true) => 0x4a4d54,
                        };
                        draw(w, &selection, 0., height, rgb(tint));
                    }
                    paint_row(&r.line, origin, metrics.line_height, w, cx);
                    if show_cursor && selection.is_empty() && n == row {
                        draw(w, &selection, 1., (height - 2.).max(1.), rgb(0x007aff));
                    }
                    if let Some(mark) = marked.as_ref().filter(|m| intersects(m)) {
                        draw(w, mark, height - 1., 1., color);
                    }
                }
                let limit = v.limit();
                let width = metrics.scrollbar_width.min(bounds.size.width);
                if limit > px(0.) && width > px(0.) {
                    let height = f32::from(bounds.size.height);
                    let thumb = (height * height / (height + f32::from(limit)))
                        .max(16.)
                        .min(height);
                    let y = (height - thumb) * f32::from(v.offset) / f32::from(limit);
                    w.paint_quad(
                        fill(
                            Bounds::new(
                                point(bounds.right() - width, bounds.top() + px(y)),
                                size(width, px(thumb)),
                            ),
                            rgba(if dark { 0xffffff60 } else { 0x11111159 }),
                        )
                        .corner_radii(width * 0.5),
                    );
                }
                #[cfg(gpui_accesskit)]
                let index = marked.as_ref().map_or(head, |mark| {
                    // GPUI anchors the panel on the caret's visual line.
                    // Expanding a mark can move that anchor across a wrap
                    // while its first character stays exactly where it was.
                    let line = &v.rows[v.row_at(selection.end)];
                    mark.start.max(line.range.start)
                });
                #[cfg(not(gpui_accesskit))]
                let index = head;
                let new = if active {
                    v.cursor(index..index, bounds, trailing)
                        .map(|rect| (rect, w.scale_factor()))
                } else {
                    None
                };
                let invalidate = new.is_some() && new != v.candidate;
                v.candidate = new;
                drop(v);
                if invalidate {
                    w.invalidate_character_coordinates();
                }
            },
        )
        .size_full()
    }
}

fn paint_row(
    line: &ShapedLine,
    origin: Point<Pixels>,
    height: Pixels,
    w: &mut Window,
    cx: &mut gpui::App,
) {
    #[cfg(gpui_accesskit)]
    let _ = line.paint(origin, height, gpui::TextAlign::Left, None, w, cx);
    #[cfg(not(gpui_accesskit))]
    let _ = line.paint(origin, height, w, cx);
}

impl Editor {
    pub(crate) fn find(&mut self, query: &str, backward: bool) -> Option<()> {
        if query.is_empty() || self.marked.is_some() {
            return None;
        }
        let r = self.selection();
        let at = if backward {
            self.text[..r.start]
                .rfind(query)
                .or_else(|| self.text.rfind(query))
        } else {
            self.text[r.end..]
                .find(query)
                .map(|i| r.end + i)
                .or_else(|| self.text.find(query))
        }?;
        self.select(at..at + query.len());
        Some(())
    }
    pub(crate) fn replace_matches(&mut self, query: &str, value: &str) -> usize {
        if query.is_empty() || self.marked.is_some() || query == value {
            return 0;
        }
        let mut matches = self.text.match_indices(query);
        let Some((start, _)) = matches.next() else {
            return 0;
        };
        let value = input::normalize(value, true);
        // A platform newline can represent exactly the current text. Do not
        // collapse mixed styles to the first character or move the selection.
        if query == value {
            return 0;
        }
        let mut end = start + query.len();
        let mut count = 1;
        for (i, _) in matches {
            end = i + query.len();
            count += 1;
        }
        // Only record the affected portion of the document in the undo log.
        let inserted_len = value.len();
        let replacement = if count == 1 {
            value
        } else {
            std::borrow::Cow::Owned(self.text[start..end].replace(query, &value))
        };
        let ranges = self
            .text
            .match_indices(query)
            .map(|(i, _)| i..i + query.len());
        let formats = self.formats.replacing(&self.text, ranges, inserted_len);
        self.select(start..end);
        self.replace_styled(None, &replacement, false, None, Some(formats));
        self.break_group();
        count
    }
}

#[cfg(test)]
#[test]
fn resolving_custom_metrics_preserves_at_least_one_visible_line() {
    let metrics = GlassTextEditorMetrics {
        font_size: px(28.),
        line_height: px(10.),
        horizontal_inset: px(f32::NAN),
        vertical_inset: px(20.),
        scrollbar_width: px(-2.),
    }
    .resolved(px(40.));
    assert_eq!(metrics.line_height, metrics.font_size);
    assert_eq!(metrics.line_height + metrics.vertical_inset * 2., px(40.));
    assert_eq!(
        metrics.horizontal_inset,
        GlassTextEditorMetrics::default().horizontal_inset
    );
    assert_eq!(metrics.scrollbar_width, px(0.));
}

#[test]
fn rich_text_prefers_distinct_faces_without_replacing_custom_families() {
    let system = gpui::font(".SystemUIFont");
    let custom = gpui::font("Explicit");
    let face = |f: &gpui::Font| {
        let italic = usize::from(f.style == gpui::FontStyle::Italic);
        let bold = usize::from(f.weight == gpui::FontWeight::BOLD);
        gpui::FontId(match f.family.as_ref() {
            "Variable" => italic,    // no separate bold face
            "Noto Sans" => 2 + bold, // no separate italic face
            "Nimbus Sans" => 4 + 2 * bold + italic,
            _ => unreachable!(),
        })
    };
    assert_eq!(
        document_family(&system, "Variable".into(), face).as_ref(),
        "Nimbus Sans"
    );
    assert_eq!(
        document_family(&system, "Nimbus Sans".into(), face).as_ref(),
        "Nimbus Sans"
    );
    assert_eq!(
        document_family(&system, "Book".into(), |_| gpui::FontId(0)).as_ref(),
        "Book"
    );
    assert_eq!(
        document_family(&custom, "Book".into(), |_| unreachable!()).as_ref(),
        "Explicit"
    );
}
