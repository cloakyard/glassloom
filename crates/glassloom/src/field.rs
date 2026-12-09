//! Single-line fields. Masking limits disclosure in rendering and editing.
//! It does not provide OS secure keyboard entry or protected memory.
use crate::{
    editor::{Editor, Layout, impl_input},
    focus::focus,
};
use gpui::{
    App, ClipboardItem, Context, EventEmitter, FocusHandle, Focusable, KeyDownEvent, MouseButton,
    MouseDownEvent, MouseMoveEvent, Render, SharedString, Window, WindowAppearance, div,
    prelude::*, px, rgba,
};
use std::{cell::RefCell, ops::Range, rc::Rc};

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
pub struct GlassFieldClipboard(Rc<RefCell<Option<String>>>);

impl GlassFieldClipboard {
    pub fn text(&self) -> Option<String> {
        self.0.borrow().clone()
    }
    pub fn set_text(&self, text: Option<String>) {
        *self.0.borrow_mut() = text;
    }
}

/// Shared implementation of [GlassTextField] and [GlassSecureField].
pub struct GlassField<const MASKED: bool> {
    prompt: SharedString,
    focus: FocusHandle,
    editor: Editor,
    layout: Layout,
    clipboard: Option<GlassFieldClipboard>,
    pointer_focus: bool,
    was_focused: bool,
    dragging: bool,
    #[cfg(target_os = "windows")]
    accessible_text: Option<Rc<crate::editor::windows_text::FieldText>>,
}

impl GlassTextField {
    pub fn text(&self) -> &str {
        &self.editor.text
    }
}
impl GlassSecureField {
    /// The unmasked value. Avoid logging or persisting this string.
    pub fn expose_secret(&self) -> &str {
        &self.editor.text
    }
}

impl<const M: bool> EventEmitter<GlassFieldSubmit> for GlassField<M> {}
impl<const M: bool> Focusable for GlassField<M> {
    fn focus_handle(&self, _: &App) -> FocusHandle {
        self.focus.clone()
    }
}

impl<const M: bool> GlassField<M> {
    pub fn new(prompt: impl Into<SharedString>, w: &mut Window, cx: &mut Context<Self>) -> Self {
        let focus = cx.focus_handle().tab_stop(true);
        cx.on_blur(&focus, w, |field, _, cx| {
            field.was_focused = false;
            field.pointer_focus = false;
            field.dragging = false;
            field.editor.marked = None;
            field.editor.break_group();
            cx.notify();
        })
        .detach();
        Self {
            prompt: prompt.into(),
            focus,
            editor: Editor::new(M),
            layout: Layout::default(),
            clipboard: None,
            pointer_focus: false,
            was_focused: false,
            dragging: false,
            #[cfg(target_os = "windows")]
            accessible_text: None,
        }
    }
    pub fn private_clipboard(mut self, board: GlassFieldClipboard) -> Self {
        self.clipboard = Some(board);
        self
    }
    pub fn set_text(&mut self, text: &str, cx: &mut Context<Self>) {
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
        cx.notify();
    }
    fn refresh(&mut self, cx: &mut Context<Self>) {
        cx.notify();
    }
    fn copy(&mut self, cut: bool, cx: &mut Context<Self>) {
        let range = self.editor.selection();
        if M || range.is_empty() {
            return;
        }
        let text = self.editor.text[range].to_owned();
        match &self.clipboard {
            Some(board) => board.set_text(Some(text)),
            None => cx.write_to_clipboard(ClipboardItem::new_string(text)),
        }
        if cut {
            self.editor.replace_separately("");
        }
    }
    fn paste(&mut self, cx: &mut Context<Self>) {
        let value = match &self.clipboard {
            Some(board) => board.text(),
            None => cx.read_from_clipboard().and_then(|item| item.text()),
        };
        if let Some(value) = value {
            self.editor.replace_separately(&value);
        }
    }
    fn key(&mut self, event: &KeyDownEvent, w: &mut Window, cx: &mut Context<Self>) {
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
        if self.editor.history_key(key, &mods) || self.editor.word_key(key, &mods, M) {
            w.prevent_default();
            cx.stop_propagation();
            cx.notify();
            return;
        }
        if mods.alt {
            return;
        }
        if primary {
            match key {
                "a" => self.select_all(cx),
                "c" | "x" => self.copy(key == "x", cx),
                "v" => self.paste(cx),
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
        cx.notify();
    }
    fn edge(&mut self, end: bool, extend: bool) {
        self.editor.break_group();
        self.editor.head = if end { self.editor.text.len() } else { 0 };
        if !extend {
            self.editor.anchor = self.editor.head;
        }
    }
}

impl_input!(GlassTextField, false);
impl_input!(GlassSecureField, true);

impl<const M: bool> Render for GlassField<M>
where
    Self: gpui::EntityInputHandler,
{
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let active = self.focus.is_focused(w);
        // GPUI dispatches on_focus after painting. Select before shaping the
        // first focused frame so a resting window never shows a stale caret.
        if active && !self.was_focused && !std::mem::take(&mut self.pointer_focus) {
            self.editor.select(0..self.editor.text.len());
        }
        self.was_focused = active;
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let label = self.editor.line(
            &self.layout,
            &self.focus,
            &self.prompt,
            M,
            active,
            cx.entity(),
        );
        let field = div()
            .id("field")
            .relative()
            .w_full()
            .h(px(24.))
            .flex()
            .items_center()
            .cursor_text()
            .px(px(5.))
            .rounded(px(6.))
            .border_1()
            .border_color(rgba(if dark { 0xffffff1c } else { 0x0000001c }))
            .bg(rgba(if dark { 0x00000064 } else { 0xffffffcf }))
            .when(active, |d| {
                d.child(
                    div()
                        .absolute()
                        .inset(px(-4.))
                        .border(px(3.))
                        .rounded(px(9.))
                        .border_color(rgba(if dark { 0x008eff88 } else { 0x287aff99 })),
                )
            })
            .track_focus(&self.focus)
            .on_key_down(cx.listener(Self::key))
            .on_mouse_down(
                MouseButton::Left,
                cx.listener(|field, e: &MouseDownEvent, w, cx| {
                    field.pointer_focus = !field.focus.is_focused(w);
                    focus(&field.focus, w, cx);
                    field.dragging = e.click_count == 1;
                    if let Some(i) = field.editor.index(&field.layout, e.position, M) {
                        field.editor.pointer(i, e.click_count, e.modifiers.shift, M);
                    }
                    cx.notify();
                }),
            )
            .on_mouse_move(cx.listener(|field, e: &MouseMoveEvent, _, cx| {
                if field.dragging
                    && e.pressed_button == Some(MouseButton::Left)
                    && let Some(i) = field.editor.index(&field.layout, e.position, M)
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
            .child(div().w_full().h(px(19.)).overflow_hidden().child(label));
        #[cfg(target_os = "windows")]
        let field = {
            use crate::windows_access::*;
            let mut node = Node::new(if M {
                Role::PasswordInput
            } else {
                Role::TextInput
            });
            node.set_label(self.prompt.to_string());
            node.add_action(Action::Focus);
            let id = node_id(&self.focus, w, cx);
            let mut field = field;
            if !M {
                if self
                    .accessible_text
                    .as_ref()
                    .is_none_or(|t| !t.matches(&self.editor.text))
                {
                    self.accessible_text = Some(Rc::new(
                        crate::editor::windows_text::FieldText::new(&self.editor.text),
                    ));
                }
                let text = self.accessible_text.as_ref().unwrap();
                text.describe(&mut node, &self.editor);
                field = field.child(text.clone().paint(id, self.layout.clone()));
                node.set_value(self.editor.text.clone());
                node.add_action(Action::SetValue);
            }
            let owner = cx.weak_entity();
            let handle = self.focus.clone();
            field.child(control(
                Some(id),
                None,
                node,
                Some(handle.clone()),
                move |req, w, cx| match (req.action, req.data) {
                    (Action::Focus, _) => focus(&handle, w, cx),
                    (Action::SetTextSelection, Some(ActionData::SetTextSelection(range))) if !M => {
                        let _ = owner.update(cx, |field, cx| {
                            if field
                                .accessible_text
                                .as_ref()
                                .is_some_and(|t| t.apply(&mut field.editor, range))
                            {
                                cx.notify();
                            }
                        });
                    }
                    (Action::SetValue, Some(ActionData::Value(text))) if !M => {
                        let _ = owner.update(cx, |field, cx| {
                            let end = field.len_utf16();
                            field.editor.break_group();
                            field.editor.replace(Some(0..end), &text, false, None);
                            field.editor.break_group();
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
            } else {
                gpui::Role::TextInput
            })
            .aria_label(self.prompt.clone())
            .aria_placeholder(self.prompt.clone())
            .when(!M && w.is_a11y_active(), |field| {
                let owner = cx.weak_entity();
                self.editor
                    .accessible(field, move |text, anchor, head, cx| {
                        let _ = owner.update(cx, |field, cx| {
                            if field.editor.apply_selection(text, anchor, head) {
                                cx.notify();
                            }
                        });
                    })
            });
        field
    }
}
