//! Styled documents and single-line fields. Masking limits disclosure in rendering and editing.
//! It does not provide OS secure keyboard entry or protected memory.
use crate::editor::contact;

use crate::{
    GlassSurface, GlassTextEditorMetrics, GlassTextFormattingCommand,
    editor::{
        Document, EditCommand, Editor, InputAppearance, Layout, impl_input, input_appearance,
    },
    focus::focus,
};
#[cfg(gpui_accesskit)]
use gpui::ScrollEvent as Wheel;
#[cfg(not(gpui_accesskit))]
use gpui::ScrollWheelEvent as Wheel;
use gpui::{
    App, Context, EventEmitter, FocusHandle, Focusable, KeyDownEvent, MouseButton, MouseDownEvent,
    MouseMoveEvent, Pixels, Render, SharedString, Window, WindowAppearance, div, prelude::*, px,
    rgba,
};
use std::{cell::RefCell, ops::Range, rc::Rc};

/// Shape of the background, outline and keyboard ring. The radius is bounded
/// by half the input height. Automatic preserves the original 6 pt field radius.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub enum GlassTextInputBorderShape {
    #[default]
    Automatic,
    Rectangle,
    RoundedRectangle(Pixels),
    Capsule,
}
impl GlassTextInputBorderShape {
    fn radius(self, height: Pixels, multiline: bool) -> Pixels {
        match self {
            Self::Automatic => px(if multiline { 12. } else { 6. }),
            Self::Rectangle => px(0.),
            Self::RoundedRectangle(r) => r.clamp(px(0.), height * 0.5),
            Self::Capsule => height * 0.5,
        }
    }
}

/// A soft-wrapping, multiline editor with styled selections. Return inserts a paragraph,
/// Tab changes focus. Keep the entity alive to preserve selection and undo.
pub type GlassTextEditor = GlassField<false, true>;

/// A regular single-line editor.
pub type GlassTextField = GlassField<false>;
/// A masked single-line editor. Copy and cut are blocked. The backing value
/// remains in ordinary application memory. Use [GlassSecureField::expose_secret]
/// only at the point of use.
pub type GlassSecureField = GlassField<true>;

/// Return was pressed. The payload deliberately contains no field value.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct GlassFieldSubmit;

/// Opt-in app-local clipboard. Pass clones to fields that may share selections.
/// Fields without an override use GPUI's system clipboard.
#[derive(Clone, Default)]
pub struct GlassFieldClipboard(Rc<RefCell<Option<ClipboardContent>>>);

enum ClipboardContent {
    Plain(String),
    Styled(crate::GlassTextDocument),
}

impl ClipboardContent {
    fn text(&self) -> &str {
        match self {
            Self::Plain(s) => s,
            Self::Styled(doc) => doc.text(),
        }
    }

    fn has_text(&self) -> bool {
        !self.text().is_empty()
    }
}

impl GlassFieldClipboard {
    pub fn text(&self) -> Option<String> {
        self.0.borrow().as_ref().map(|item| item.text().to_owned())
    }
    /// Whether the local clipboard contains nonempty plain or styled text.
    /// This borrows the text without copying it. Read [Self::text] on activation
    /// because another field may have changed the clipboard since the last render.
    pub fn has_text(&self) -> bool {
        self.0
            .borrow()
            .as_ref()
            .is_some_and(ClipboardContent::has_text)
    }
    pub fn set_text(&self, text: Option<String>) {
        *self.0.borrow_mut() = text.map(ClipboardContent::Plain);
    }
    pub(crate) fn copy_from(&self, editor: &Editor) {
        let range = editor.selection();
        *self.0.borrow_mut() = Some(if editor.document.is_some() {
            ClipboardContent::Styled(editor.snapshot(range))
        } else {
            ClipboardContent::Plain(editor.text[range].to_owned())
        });
    }
    pub(crate) fn paste_into(&self, editor: &mut Editor) -> bool {
        // An empty replacement would delete the selection. Recheck even when
        // Paste was enabled before the menu or keyboard action was dispatched.
        match self.0.borrow().as_ref().filter(|item| item.has_text()) {
            Some(ClipboardContent::Plain(s)) => editor.replace_separately(s),
            Some(ClipboardContent::Styled(doc)) => editor.paste_document(doc),
            None => return false,
        }
        true
    }
}

/// Shared implementation of [GlassTextField], [GlassSecureField] and [GlassTextEditor].
pub struct GlassField<const MASKED: bool, const MULTILINE: bool = false> {
    height: Pixels,
    metrics: Option<GlassTextEditorMetrics>,
    shape: GlassTextInputBorderShape,
    strength: Option<f32>,
    opaque: bool,
    appearance: InputAppearance,
    focus: FocusHandle,
    editor: Editor,
    layout: Layout,
    clipboard: Option<GlassFieldClipboard>,
    pointer_focus: bool,
    was_focused: bool,
    dragging: bool,
    contact: contact::Selection,
}

impl<const L: bool> GlassField<false, L> {
    pub fn text(&self) -> &str {
        &self.editor.text
    }
}
impl GlassTextEditor {
    /// Use explicit text and inset metrics in place of shape-dependent padding.
    pub fn metrics(mut self, metrics: GlassTextEditorMetrics) -> Self {
        self.metrics = Some(metrics);
        self
    }

    /// Reflow without replacing the note, selection or undo history.
    /// Pass None to restore automatic padding for the current shape.
    pub fn set_metrics(&mut self, metrics: Option<GlassTextEditorMetrics>, cx: &mut Context<Self>) {
        self.contact.interrupt();
        self.metrics = metrics;
        cx.notify();
    }

    /// Take an owned snapshot. The snapshot excludes selection and undo history.
    pub fn document(&self) -> crate::GlassTextDocument {
        self.editor.snapshot(0..self.editor.text.len())
    }
    /// Open a validated document, replacing any composition and undo history.
    /// The caret starts at the end, as for `set_text`.
    pub fn set_document(&mut self, document: crate::GlassTextDocument, cx: &mut Context<Self>) {
        self.editor.open_document(document);
        self.refresh(cx);
    }
    /// Non-plain spans in UTF-8 byte order. The system clipboard exports plain text.
    pub fn spans(&self) -> &[crate::GlassTextSpan] {
        &self.editor.formats.spans
    }
    pub fn command_state(&self, command: GlassTextFormattingCommand) -> crate::CheckState {
        self.editor.formats.state(self.editor.selection(), command)
    }
    /// A mixed selection becomes uniform. Attribute commands need a selection.
    pub fn format(&mut self, command: GlassTextFormattingCommand, cx: &mut Context<Self>) -> bool {
        if !self.editor.format(command) {
            return false;
        }
        self.refresh(cx);
        true
    }

    /// Select a UTF-16 range, as used by GPUI input handlers. A boundary inside
    /// a surrogate pair rounds forward. Active composition takes priority.
    pub fn select_utf16(&mut self, range: Range<usize>, cx: &mut Context<Self>) {
        if self.editor.marked.is_none() {
            self.editor.select(self.editor.bytes(range));
            self.refresh(cx);
        }
    }
    /// Replace the selection as one undo step.
    pub fn replace_selection(&mut self, value: &str, cx: &mut Context<Self>) {
        if self.editor.marked.is_none() {
            self.editor.replace_separately(value);
            self.refresh(cx);
        }
    }
    /// Find a literal match, wrapping at either document edge. Search starts
    /// beyond the selection. Return the matched range in UTF-16 units.
    pub fn find_next(
        &mut self,
        query: &str,
        backward: bool,
        cx: &mut Context<Self>,
    ) -> Option<Range<usize>> {
        self.editor.find(query, backward)?;
        self.refresh(cx);
        Some(self.selection_utf16())
    }
    /// Replace all non-overlapping literal matches as one undo step.
    pub fn replace_all(&mut self, query: &str, value: &str, cx: &mut Context<Self>) -> usize {
        let count = self.editor.replace_matches(query, value);
        if count > 0 {
            self.refresh(cx);
        }
        count
    }
    pub fn can_undo(&self) -> bool {
        self.editor.marked.is_none() && self.editor.can_replay(false)
    }
    pub fn can_redo(&self) -> bool {
        self.editor.marked.is_none() && self.editor.can_replay(true)
    }
    pub fn undo(&mut self, cx: &mut Context<Self>) {
        self.edit(EditCommand::Undo, cx)
    }
    pub fn redo(&mut self, cx: &mut Context<Self>) {
        self.edit(EditCommand::Redo, cx)
    }
}

impl GlassSecureField {
    /// The unmasked value. Avoid logging or persisting this string.
    pub fn expose_secret(&self) -> &str {
        &self.editor.text
    }
}

impl<const M: bool, const L: bool> EventEmitter<GlassFieldSubmit> for GlassField<M, L> {}
impl<const M: bool, const L: bool> Focusable for GlassField<M, L> {
    fn focus_handle(&self, _: &App) -> FocusHandle {
        self.focus.clone()
    }
}

impl<const M: bool, const L: bool> GlassField<M, L> {
    pub fn new(prompt: impl Into<SharedString>, w: &mut Window, cx: &mut Context<Self>) -> Self {
        let focus = cx.focus_handle().tab_stop(true);
        cx.on_blur(&focus, w, |field, _, cx| {
            field.contact.interrupt();
            field.was_focused = false;
            field.pointer_focus = false;
            field.dragging = false;
            field.editor.unmark();
            cx.notify();
        })
        .detach();
        let mut editor = Editor::new(M);
        if L && !M {
            editor.document = Some(Document::default());
        }
        Self {
            metrics: None,
            height: px(if L { 176. } else { 24. }),
            shape: Default::default(),
            strength: None,
            opaque: false,
            appearance: InputAppearance::new(prompt),
            focus,
            editor,
            layout: Layout::default(),
            clipboard: None,
            pointer_focus: false,
            was_focused: false,
            dragging: false,
            contact: Default::default(),
        }
    }

    input_appearance!();

    /// Set the field's height, including its hit area. The minimum is
    /// 24 points for single-line fields and 40 for multiline editors.
    pub fn height(mut self, height: Pixels) -> Self {
        if f32::from(height).is_finite() {
            self.height = height.max(px(if L { 40. } else { 24. }));
        }
        self
    }

    pub(crate) fn composing(&self) -> bool {
        self.editor.marked.is_some()
    }

    pub fn border_shape(mut self, shape: GlassTextInputBorderShape) -> Self {
        self.shape = shape;
        self
    }
    pub fn set_border_shape(&mut self, shape: GlassTextInputBorderShape, cx: &mut Context<Self>) {
        self.shape = shape;
        cx.notify();
    }
    /// Opt into the shared glass surface in place of the standard field fill.
    pub fn strength(mut self, strength: f32) -> Self {
        self.strength = Some(strength);
        self
    }
    /// Use None to restore the standard field fill without losing the edit.
    pub fn set_strength(&mut self, strength: Option<f32>, cx: &mut Context<Self>) {
        self.strength = strength;
        cx.notify();
    }
    pub fn opaque(mut self, opaque: bool) -> Self {
        self.opaque = opaque;
        self
    }
    pub fn private_clipboard(mut self, board: GlassFieldClipboard) -> Self {
        self.clipboard = Some(board);
        self
    }
    pub fn set_text(&mut self, text: &str, cx: &mut Context<Self>) {
        self.contact.interrupt();
        self.editor.reset(text);
        cx.notify();
    }
    pub fn is_empty(&self) -> bool {
        self.editor.text.is_empty()
    }
    pub fn len_utf16(&self) -> usize {
        self.editor.text.encode_utf16().count()
    }
    pub fn selection_utf16(&self) -> Range<usize> {
        self.editor.units(self.editor.selection())
    }
    pub fn select_all(&mut self, cx: &mut Context<Self>) {
        self.editor.select(0..self.editor.text.len());
        self.refresh(cx);
    }
    fn refresh(&mut self, cx: &mut Context<Self>) {
        self.editor.caret_end = None;
        self.contact.interrupt();
        if let Some(d) = &self.editor.document {
            d.reveal();
        }
        cx.notify();
    }
    fn edit(&mut self, command: EditCommand, cx: &mut Context<Self>) {
        self.contact.interrupt();
        self.editor.execute(command, self.clipboard.as_ref(), cx);
        self.refresh(cx);
    }

    fn pointer_index(&mut self, p: gpui::Point<Pixels>) -> Option<usize> {
        self.editor.pointer_index(&self.layout, p, M)
    }
    fn key(&mut self, event: &KeyDownEvent, w: &mut Window, cx: &mut Context<Self>) {
        self.contact.interrupt();
        let key = event.keystroke.key.as_str();
        let mods = event.keystroke.modifiers;
        let primary = if cfg!(target_os = "macos") {
            mods.platform
        } else {
            mods.control
        };
        // Never allow an export shortcut to bubble to the host, even during composition.
        if M && (mods.control || mods.platform) && matches!(key, "c" | "x") {
            cx.stop_propagation();
            w.prevent_default();
            return;
        }
        if self.editor.marked.is_some() {
            return;
        }
        let row_key = match (primary, key) {
            (false, "up" | "down" | "home" | "end" | "pageup" | "pagedown") => Some(key),
            (true, "left") if cfg!(target_os = "macos") => Some("home"),
            (true, "right") if cfg!(target_os = "macos") => Some("end"),
            _ => None,
        };
        if let Some(doc) = self.editor.document.clone()
            && let Some(row_key) = row_key
            && !mods.alt
            && (primary || (!mods.control && !mods.platform))
        {
            doc.navigate(&mut self.editor, row_key, mods.shift);
            w.prevent_default();
            cx.stop_propagation();
            cx.notify();
            return;
        }
        if mods == Default::default()
            && matches!(key, "left" | "right")
            && self.editor.visual_step(&self.layout, key == "right")
        {
            w.prevent_default();
            cx.stop_propagation();
            cx.notify();
            return;
        }
        if self.editor.history_key(key, &mods) || self.editor.word_key(key, &mods, M) {
            w.prevent_default();
            cx.stop_propagation();
            self.refresh(cx);
            return;
        }
        if mods.alt {
            return;
        }
        if primary {
            match key {
                "b" | "i" | "u" if L && !mods.shift && !self.editor.selection().is_empty() => {
                    let command = match key {
                        "b" => GlassTextFormattingCommand::Bold,
                        "i" => GlassTextFormattingCommand::Italic,
                        _ => GlassTextFormattingCommand::Underline,
                    };
                    self.editor.format(command);
                }
                "home" | "end" | "up" | "down" if L => {
                    self.edge(matches!(key, "end" | "down"), mods.shift)
                }
                "a" => self.select_all(cx),
                "c" => self.edit(EditCommand::Copy, cx),
                "x" => self.edit(EditCommand::Cut, cx),
                "v" => self.edit(EditCommand::Paste, cx),
                "left" | "right" if cfg!(target_os = "macos") => {
                    self.edge(key == "right", mods.shift)
                }
                _ => return,
            }
        } else if mods.control || mods.platform {
            return;
        } else {
            match key {
                "home" | "end" => self.edge(key == "end", mods.shift),
                "left" | "right" => self.editor.step(key == "right", mods.shift),
                "delete" | "backspace" => {
                    self.editor.delete(key == "delete");
                }
                "enter" if L => self.editor.replace_separately("\n"),
                "enter" => {
                    if !event.is_held {
                        self.select_all(cx);
                        cx.emit(GlassFieldSubmit);
                    }
                }
                "tab" => {
                    #[cfg(gpui_accesskit)]
                    if mods.shift {
                        w.focus_prev(cx);
                    } else {
                        w.focus_next(cx);
                    }
                    #[cfg(not(gpui_accesskit))]
                    if mods.shift {
                        w.focus_prev();
                    } else {
                        w.focus_next();
                    }
                }
                _ => return,
            }
        }
        w.prevent_default();
        cx.stop_propagation();
        self.refresh(cx);
    }
    fn edge(&mut self, end: bool, extend: bool) {
        self.editor.break_group();
        self.editor.head = if end { self.editor.text.len() } else { 0 };
        if !extend {
            self.editor.anchor = self.editor.head;
        }
    }
}

impl<const M: bool, const L: bool> contact::TextTarget for GlassField<M, L> {
    const MASKED: bool = M;
    fn parts(&mut self) -> (&mut Editor, &Layout) {
        (&mut self.editor, &self.layout)
    }
    fn begin_selection(&mut self, w: &mut Window, cx: &mut Context<Self>) {
        self.pointer_focus = !self.focus.is_focused(w);
        self.dragging = false;
        focus(&self.focus, w, cx);
    }
}

impl_input!(GlassTextField, false);
impl_input!(GlassTextEditor, false);
impl_input!(GlassSecureField, true);

impl<const M: bool, const L: bool> Render for GlassField<M, L>
where
    Self: gpui::EntityInputHandler,
{
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let active = self.focus.is_focused(w);
        // GPUI dispatches on_focus after painting. Select before shaping the
        // first focused frame so a resting window never shows a stale caret.
        if !L && active && !self.was_focused && !std::mem::take(&mut self.pointer_focus) {
            self.editor.select(0..self.editor.text.len());
        }
        self.was_focused = active;
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let radius = self.shape.radius(self.height, L);
        let surface = self.strength.map(|value| {
            GlassSurface::at_strength(value, radius)
                .opaque(self.opaque)
                .with_adaptive_foreground(w)
        });
        self.editor.ink = surface.as_ref().map(|(_, ink)| *ink);
        let metrics = self
            .metrics
            .unwrap_or_else(|| GlassTextEditorMetrics {
                horizontal_inset: px(11.).max(radius * 0.75 + px(1.)),
                ..Default::default()
            })
            .resolved(self.height);
        let label = if let Some(doc) = &self.editor.document {
            doc.paint(
                &self.editor,
                metrics,
                &self.focus,
                &self.appearance,
                active,
                cx.entity(),
            )
            .into_any_element()
        } else {
            self.editor
                .line(
                    &self.layout,
                    &self.focus,
                    &self.appearance,
                    M,
                    active,
                    cx.entity(),
                )
                .into_any_element()
        };
        let field = div()
            .id("field")
            .relative()
            .w_full()
            .h(self.height)
            .flex()
            .items_center()
            .cursor_text()
            .px(if L {
                metrics.horizontal_inset - px(1.)
            } else {
                px(5.) + (radius - px(6.)).max(px(0.)) * 0.5
            })
            .rounded(radius)
            .border_1()
            .border_color(rgba(if dark { 0xffffff1c } else { 0x0000001c }))
            .map(|d| match surface {
                Some((face, _)) => d.child(face),
                None => d.bg(rgba(if dark { 0x00000064 } else { 0xffffffcf })),
            })
            .when(active && self.appearance.focus_ring, |d| {
                d.child(
                    div()
                        .absolute()
                        .inset(px(-4.))
                        .border(px(3.))
                        .rounded(radius + px(3.))
                        .border_color(rgba(if dark { 0x008eff88 } else { 0x287aff99 })),
                )
            })
            .track_focus(&self.focus)
            .map(|el| self.editor.with_commands(el, cx, Self::edit))
            .on_key_down(cx.listener(Self::key))
            .on_mouse_down(
                MouseButton::Left,
                cx.listener(|field, e: &MouseDownEvent, w, cx| {
                    if w.is_touch_tap() {
                        return;
                    }
                    field.pointer_focus = !field.focus.is_focused(w);
                    focus(&field.focus, w, cx);
                    field.dragging = e.click_count == 1;
                    if let Some(i) = field.pointer_index(e.position) {
                        field.editor.pointer(i, e.click_count, e.modifiers.shift, M);
                    }
                    cx.notify();
                }),
            )
            .on_mouse_move(cx.listener(|field, e: &MouseMoveEvent, _, cx| {
                if field.dragging
                    && e.pressed_button == Some(MouseButton::Left)
                    && let Some(i) = field.pointer_index(e.position)
                {
                    field.editor.head = i;
                    cx.notify();
                }
            }))
            .on_mouse_up(
                MouseButton::Left,
                cx.listener(|field, _, _, _| field.dragging = false),
            )
            .on_mouse_up_out(
                MouseButton::Left,
                cx.listener(|field, _, _, _| field.dragging = false),
            )
            .child(
                div()
                    .w_full()
                    .h(if L {
                        self.height - metrics.vertical_inset * 2.
                    } else {
                        px(19.)
                    })
                    .overflow_hidden()
                    .child(label),
            )
            .child(
                self.contact
                    .layer(cx.weak_entity(), &self.editor, &self.layout, active),
            );
        let field = if L {
            let scroll = cx.listener(move |field: &mut Self, e: &Wheel, _, cx| {
                let delta = e.delta.pixel_delta(metrics.line_height);
                if delta.y.abs() >= delta.x.abs()
                    && field
                        .editor
                        .document
                        .as_ref()
                        .is_some_and(|doc| doc.scroll(delta.y))
                {
                    cx.stop_propagation();
                    cx.notify();
                }
            });
            #[cfg(gpui_accesskit)]
            let field = field.on_scroll(scroll);
            #[cfg(not(gpui_accesskit))]
            let field = field.on_scroll_wheel(scroll);
            field
        } else {
            field
        };
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let field = {
            use crate::editor::mac::{self, Request, Role};
            let owner = cx.weak_entity();
            let role = if M {
                Role::Secure
            } else if L {
                Role::Document
            } else {
                Role::Field
            };
            field.child(mac::element(
                self.appearance.prompt.clone(),
                role,
                &self.editor,
                &self.layout,
                self.focus.clone(),
                false,
                true,
                move |request, w, cx| {
                    let _ = owner.update(cx, |field, cx| match request {
                        Request::Focus | Request::Press => focus(&field.focus, w, cx),
                        _ if M || field.editor.marked.is_some() => return,
                        Request::Select(range) => {
                            field.editor.select(field.editor.bytes(range));
                            field.refresh(cx);
                        }
                        Request::ReplaceSelection(value) => {
                            field.editor.replace_separately(&value);
                            field.refresh(cx);
                        }
                        Request::Replace(value) => {
                            field
                                .editor
                                .replace(Some(0..usize::MAX), &value, false, None);
                            field.refresh(cx);
                        }
                    });
                },
            ))
        };
        #[cfg(target_os = "windows")]
        let field = {
            use crate::windows_access::*;
            let mut node = Node::new(if M {
                Role::PasswordInput
            } else if L {
                Role::MultilineTextInput
            } else {
                Role::TextInput
            });
            node.set_label(self.appearance.prompt.to_string());
            node.add_action(Action::Focus);
            let id = node_id(&self.focus, w, cx);
            let node = self
                .editor
                .describe_windows_text(node, id, self.layout.clone(), M);
            let owner = cx.weak_entity();
            let handle = self.focus.clone();
            field.child(control_with_node(
                Some(id),
                None,
                node,
                Some(handle.clone()),
                move |req, w, cx| match (req.action, req.data) {
                    (Action::Focus, _) => focus(&handle, w, cx),
                    (Action::SetTextSelection, Some(ActionData::SetTextSelection(range))) if !M => {
                        let _ = owner.update(cx, |field, cx| {
                            if field.editor.select_windows_text(range) {
                                field.contact.interrupt();
                                cx.notify();
                            }
                        });
                    }
                    (Action::SetValue, Some(ActionData::Value(text))) if !M => {
                        let _ = owner.update(cx, |field, cx| {
                            field.contact.interrupt();
                            field.editor.replace_windows_value(&text);
                            cx.notify();
                        });
                    }
                    _ => {}
                },
            ))
        };
        #[cfg(gpui_accesskit)]
        let field = field
            .role(if M {
                gpui::Role::PasswordInput
            } else if L {
                gpui::Role::MultilineTextInput
            } else {
                gpui::Role::TextInput
            })
            .aria_label(self.appearance.prompt.clone())
            .aria_placeholder(self.appearance.prompt.clone())
            .when(!M && w.is_a11y_active(), |field| {
                let owner = cx.weak_entity();
                self.editor.accessible(
                    field,
                    self.layout.clone(),
                    w.scale_factor(),
                    move |text, anchor, head, cx| {
                        let _ = owner.update(cx, |field, cx| {
                            if field.editor.apply_selection(text, anchor, head) {
                                field.refresh(cx);
                            }
                        });
                    },
                )
            });
        field
    }
}
