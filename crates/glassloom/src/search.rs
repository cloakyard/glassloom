//! A single-line platform input handler and a keyboard-driven search toolbar.
#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
mod mac;
use crate::editor::{
    EditCommand, Editor, InputAppearance, Layout, contact, impl_input, input_appearance,
};
use crate::{GlassMaterial, GlassSurface, GlassTextStyle, focus::focus};
use gpui::{
    App, Context, EventEmitter, FocusHandle, Focusable, FontWeight, KeyDownEvent, MouseButton,
    MouseDownEvent, MouseMoveEvent, PathBuilder, Render, SharedString, Window, WindowAppearance,
    canvas, div, point, prelude::*, px, rgb, rgba,
};

/// One intentional submission, after any highlighted completion has replaced the query.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct GlassSearchSubmit {
    pub query: String,
    pub scope: usize,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Choice {
    Scope(usize),
    Completion(usize),
}

type Suggestions = Box<dyn Fn(&str, usize) -> Vec<SharedString>>;
type SuggestionRenderer = Box<dyn Fn(&SharedString, bool) -> gpui::AnyElement>;

/// Keep this entity alive between renders. Observe it for query and scope changes,
/// and subscribe to [GlassSearchSubmit] for explicit submissions.
pub struct GlassSearch {
    appearance: InputAppearance,
    focus: FocusHandle,
    editor: Editor,
    layout: Layout,
    dragging: bool,
    contact: contact::Selection,
    presented: bool,
    scopes: Vec<SharedString>,
    scope: usize,
    provider: Option<Suggestions>,
    renderer: Option<SuggestionRenderer>,
    options: Vec<SharedString>,
    popup_scroll: gpui::ScrollHandle,
    cursor: Option<Choice>,
}

impl EventEmitter<GlassSearchSubmit> for GlassSearch {}
impl Focusable for GlassSearch {
    fn focus_handle(&self, _: &App) -> FocusHandle {
        self.focus.clone()
    }
}

impl GlassSearch {
    pub fn new(prompt: impl Into<SharedString>, w: &mut Window, cx: &mut Context<Self>) -> Self {
        let focus = cx.focus_handle().tab_stop(true);
        cx.on_focus(&focus, w, |s, w, cx| {
            s.presented = true;
            w.refresh();
            cx.notify();
        })
        .detach();
        cx.on_blur(&focus, w, |s, w, cx| {
            s.presented = false;
            s.contact.interrupt();
            s.dragging = false;
            s.editor.unmark();
            s.close_options();
            w.refresh();
            cx.notify();
        })
        .detach();
        Self {
            appearance: InputAppearance::new(prompt),
            focus,
            editor: Editor::new(false),
            layout: Default::default(),
            dragging: false,
            contact: Default::default(),
            presented: false,
            scopes: Vec::new(),
            scope: 0,
            provider: None,
            renderer: None,
            options: Vec::new(),
            popup_scroll: gpui::ScrollHandle::new(),
            cursor: None,
        }
    }

    input_appearance!();

    pub fn scopes<S: Into<SharedString>>(mut self, scopes: impl IntoIterator<Item = S>) -> Self {
        self.scopes = scopes.into_iter().map(Into::into).collect();
        self
    }
    /// Supply completions in display order. The first eight appear under the field.
    pub fn suggestions(
        mut self,
        provider: impl Fn(&str, usize) -> Vec<SharedString> + 'static,
    ) -> Self {
        self.provider = Some(Box::new(provider));
        self
    }
    /// Paint custom completion content, such as an icon followed by text.
    /// Return a fresh, noninteractive element for the 24 pt row. The second
    /// argument indicates keyboard selection. The provider's original string
    /// remains the accessible label and the value committed on activation.
    pub fn render_suggestion<E: IntoElement>(
        mut self,
        render: impl Fn(&SharedString, bool) -> E + 'static,
    ) -> Self {
        self.renderer = Some(Box::new(move |name, selected| {
            render(name, selected).into_any_element()
        }));
        self
    }
    pub fn query(&self) -> &str {
        &self.editor.text
    }
    /// The current selection in UTF-16 code units. A collapsed range is the caret.
    pub fn selection_utf16(&self) -> std::ops::Range<usize> {
        self.editor.units(self.editor.selection())
    }
    pub fn scope(&self) -> usize {
        self.scope
    }
    /// Update the scope from the host without presenting the field or moving
    /// keyboard focus. An invalid or unchanged index leaves the current
    /// completion and its selection intact.
    pub fn set_scope(&mut self, index: usize, cx: &mut Context<Self>) -> bool {
        if index >= self.scopes.len() || index == self.scope {
            return false;
        }
        self.scope = index;
        self.refresh(cx);
        true
    }
    pub fn is_presented(&self) -> bool {
        self.presented
    }
    pub fn set_query(&mut self, text: &str, cx: &mut Context<Self>) {
        self.contact.interrupt();
        self.editor.reset(text);
        self.close_options();
        cx.notify();
    }
    fn present(&mut self, w: &mut Window, cx: &mut Context<Self>) {
        focus(&self.focus, w, cx);
        self.presented = true;
        cx.notify();
    }

    fn close_options(&mut self) {
        self.options.clear();
        self.popup_scroll.set_offset(Default::default());
        self.cursor = None;
    }
    /// Recompute suggestions after a change in the host's data.
    pub fn refresh(&mut self, cx: &mut Context<Self>) {
        self.editor.caret_end = None;
        self.contact.interrupt();
        self.close_options();
        if self.presented
            && !self.query().is_empty()
            && self.editor.marked.is_none()
            && let Some(provider) = &self.provider
        {
            self.options = provider(self.query(), self.scope);
            self.options.truncate(8);
        }
        cx.notify();
    }
    fn submit(&mut self, cx: &mut Context<Self>) {
        if let Some(Choice::Completion(i)) = self.cursor {
            let completion = self.options[i].clone();
            self.set_query(&completion, cx);
        } else {
            self.editor.select(0..self.editor.text.len());
        }
        self.close_options();
        cx.emit(GlassSearchSubmit {
            query: self.query().to_owned(),
            scope: self.scope,
        });
        cx.notify();
    }
    fn switch_scope(&mut self, index: usize, cx: &mut Context<Self>) {
        self.scope = index;
        self.refresh(cx);
        self.cursor = Some(Choice::Scope(index));
    }

    // An accessibility client may act on a row after the provider refreshed.
    // Never submit the new occupant of the old slot.
    fn current(&self, choice: Choice, expected: &SharedString) -> bool {
        let current = match choice {
            Choice::Scope(i) => self.scopes.get(i),
            Choice::Completion(i) => self.options.get(i),
        };
        self.presented && self.editor.marked.is_none() && current == Some(expected)
    }

    fn activate(
        &mut self,
        choice: Choice,
        expected: &SharedString,
        w: &mut Window,
        cx: &mut Context<Self>,
    ) {
        if !self.current(choice, expected) {
            return;
        }
        focus(&self.focus, w, cx);
        match choice {
            Choice::Scope(i) => self.switch_scope(i, cx),
            Choice::Completion(_) => {
                self.cursor = Some(choice);
                self.submit(cx);
            }
        }
    }

    fn choice(
        &self,
        row: gpui::Stateful<gpui::Div>,
        choice: Choice,
        label: &SharedString,
        cx: &mut Context<Self>,
    ) -> gpui::Stateful<gpui::Div> {
        let owner = cx.weak_entity();
        let expected = label.clone();
        let activate = move |w: &mut Window, cx: &mut App| {
            let _ = owner.update(cx, |s, cx| s.activate(choice, &expected, w, cx));
        };
        let row = match (&self.renderer, choice) {
            (Some(render), Choice::Completion(_)) => {
                row.child(render(label, self.cursor == Some(choice)))
            }
            _ => row.child(label.clone()),
        };
        let row = row.on_click({
            let activate = activate.clone();
            move |_, w, cx| activate(w, cx)
        });
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let row = row.child(mac::element(self, Some(choice), label.clone(), cx));
        #[cfg(gpui_accesskit)]
        let row = {
            let row = match choice {
                Choice::Scope(i) => row
                    .role(gpui::Role::RadioButton)
                    .aria_toggled((self.scope == i).into()),
                Choice::Completion(i) => row
                    .role(gpui::Role::ListBoxOption)
                    .aria_selected(self.cursor == Some(choice))
                    .aria_position_in_set(i + 1)
                    .aria_size_of_set(self.options.len()),
            };
            // A deferred popup is outside the entry's accessibility subtree.
            // Bind its active row to the same handle without blurring the editor.
            row.aria_label(label.clone())
                .when(self.cursor == Some(choice), |row| {
                    row.track_focus(&self.focus)
                        .map(|el| self.editor.with_commands(el, cx, Self::edit))
                        .on_key_down(cx.listener(Self::key))
                })
                .on_a11y_action(gpui::AccessibleAction::Click, move |_, w, cx| {
                    activate(w, cx)
                })
        };
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let row = {
            use crate::windows_access::*;
            let mut node = match choice {
                Choice::Scope(i) => {
                    let mut n = Node::new(Role::RadioButton);
                    n.set_toggled((self.scope == i).into());
                    n.set_selected(self.scope == i);
                    n
                }
                Choice::Completion(_) => {
                    let mut n = Node::new(Role::ListBoxOption);
                    n.set_selected(self.cursor == Some(choice));
                    n
                }
            };
            node.set_label(label.to_string());
            node.add_action(Action::Click);
            let focused = (self.cursor == Some(choice)).then(|| self.focus.clone());
            row.child(control(None, None, node, focused, move |req, w, cx| {
                if req.action == Action::Click {
                    activate(w, cx)
                }
            }))
        };
        row
    }

    fn edit(&mut self, command: EditCommand, cx: &mut Context<Self>) {
        self.contact.interrupt();
        if command == EditCommand::SelectAll {
            self.cursor = None;
        }
        if self.editor.execute(command, None, cx) {
            self.refresh(cx);
        } else {
            cx.notify();
        }
    }

    fn key(&mut self, event: &KeyDownEvent, w: &mut Window, cx: &mut Context<Self>) {
        self.contact.interrupt();
        if self.editor.marked.is_some() {
            return;
        }
        let key = event.keystroke.key.as_str();
        let mods = event.keystroke.modifiers;
        if mods.control
            && !mods.alt
            && !mods.platform
            && !mods.shift
            && self.scopes.len() > 1
            && matches!(key, "pageup" | "pagedown")
        {
            let count = self.scopes.len();
            let step = if key == "pageup" { count - 1 } else { 1 };
            self.switch_scope((self.scope + step) % count, cx);
            w.prevent_default();
        } else if let Some(command) = EditCommand::shortcut(key, mods) {
            self.edit(command, cx);
            w.prevent_default();
            cx.stop_propagation();
            return;
        } else if self.editor.word_key(key, &mods, false) {
            if matches!(key, "delete" | "backspace") {
                self.refresh(cx);
            }
            w.prevent_default();
        } else if mods.platform || mods.control || mods.alt {
            return;
        } else {
            match key {
                "up" | "down" if !self.options.is_empty() => {
                    let last = self.options.len() - 1;
                    let selected = match (key, self.cursor) {
                        ("down", Some(Choice::Completion(i))) => Some((i + 1).min(last)),
                        ("down", _) => Some(0),
                        (_, Some(Choice::Completion(i))) => i.checked_sub(1),
                        _ => Some(last),
                    };
                    // Scopes occupy the first child in the bounded popup.
                    self.cursor = selected.map(Choice::Completion);
                    let row = selected.map_or(0, |i| i + usize::from(!self.scopes.is_empty()));
                    self.popup_scroll.scroll_to_item(row);
                }
                "enter" => {
                    if !event.is_held {
                        self.submit(cx);
                    }
                }
                "escape" => {
                    if !self.options.is_empty() {
                        self.close_options();
                    } else if self.cursor.is_some() {
                        self.cursor = None;
                    } else {
                        // The focus observer may run after the next frame is scheduled.
                        // Collapse the scope strip in the same update as the cleared field.
                        self.presented = false;
                        self.set_query("", cx);
                        #[cfg(gpui_accesskit)]
                        w.blur(cx);
                        #[cfg(not(gpui_accesskit))]
                        w.blur();
                    }
                }
                "left" | "right" => {
                    let right = key == "right";
                    if mods.shift || !self.editor.visual_step(&self.layout, right) {
                        self.editor.step(right, mods.shift);
                    }
                }
                "backspace" | "delete" => {
                    self.editor.delete(key == "delete");
                    self.refresh(cx);
                }
                _ => return,
            }
        }
        if matches!(key, "left" | "right") {
            self.cursor = None;
        }
        cx.stop_propagation();
        cx.notify();
    }
}

impl contact::TextTarget for GlassSearch {
    const MASKED: bool = false;
    fn parts(&mut self) -> (&mut Editor, &Layout) {
        (&mut self.editor, &self.layout)
    }
    fn begin_selection(&mut self, w: &mut Window, cx: &mut Context<Self>) {
        self.present(w, cx);
        self.dragging = false;
        self.cursor = None;
    }
}

impl_input!(GlassSearch, false);

fn magnifier(diameter: f32, color: gpui::Hsla) -> impl IntoElement {
    canvas(
        |_, _, _| (),
        move |bounds, _, w, _| {
            let unit = bounds.size.width / 16.;
            let mut path = PathBuilder::stroke(unit * 1.6);
            let at = |x, y| bounds.origin + point(unit * x, unit * y);
            path.move_to(at(12., 6.5));
            for i in 1..=48 {
                let angle = std::f32::consts::TAU * i as f32 / 48.;
                path.line_to(at(6.5 + angle.cos() * 5.5, 6.5 + angle.sin() * 5.5));
            }
            path.move_to(at(10.4, 10.4));
            path.line_to(at(15., 15.));
            if let Ok(path) = path.build() {
                w.paint_path(path, color);
            }
        },
    )
    .size(px(diameter))
    .flex_none()
}

/// A centered empty state in a bounded result area. Its text remains
/// accessible and the content can scroll when it exceeds the available height.
#[derive(IntoElement)]
pub struct GlassContentUnavailableView {
    id: gpui::ElementId,
    search: bool,
    style: GlassTextStyle,
    title: SharedString,
    description: Option<SharedString>,
    action: Option<gpui::AnyElement>,
}

impl GlassContentUnavailableView {
    /// Supply a localized title and a stable ID for the scroll area.
    pub fn new(id: impl Into<gpui::ElementId>, title: impl Into<SharedString>) -> Self {
        // The SwiftUI empty-state label uses a slightly tighter line box.
        let mut style = GlassTextStyle::TITLE_3;
        style.line_height = px(19.);
        Self {
            id: id.into(),
            search: false,
            style,
            title: title.into(),
            description: None,
            action: None,
        }
    }
    pub fn search(query: &str) -> Self {
        Self {
            search: true,
            ..Self::new("empty-search", format!("No Results for “{query}”"))
                .description("Check the spelling or try a new search.")
        }
    }
    pub fn description(mut self, value: impl Into<SharedString>) -> Self {
        self.description = Some(value.into());
        self
    }
    /// Scale the title and description together. The description wraps at
    /// 24 em or the available width. An action supplies its own typography.
    pub fn text_style(mut self, style: GlassTextStyle) -> Self {
        self.style = style;
        self
    }
    /// Add a recovery action, typically a regular-size [crate::GlassButton].
    pub fn action(mut self, action: impl IntoElement) -> Self {
        self.action = Some(action.into_any_element());
        self
    }
}

impl RenderOnce for GlassContentUnavailableView {
    fn render(self, w: &mut Window, cx: &mut App) -> impl IntoElement {
        let night = dark(w);
        // A recovery action may receive Tab focus below wrapped content.
        // Reveal it on entry only, so the reader can still scroll back up.
        let recovery = self.action.as_ref().map(|_| {
            let state = w.use_keyed_state(self.id.clone(), cx, |w, cx| {
                let scope = cx.focus_handle();
                let scroll = gpui::ScrollHandle::new();
                cx.on_focus_in(
                    &scope,
                    w,
                    move |(scope, scroll): &mut (gpui::FocusHandle, gpui::ScrollHandle), w, _| {
                        // Focus notifications can arrive during paint, when refresh is
                        // ignored. Recheck ownership before revealing the action.
                        let scope = scope.clone();
                        let scroll = scroll.clone();
                        w.on_next_frame(move |w, cx| {
                            if scope.contains_focused(w, cx) {
                                scroll.scroll_to_bottom();
                                w.refresh();
                            }
                        });
                    },
                )
                .detach();
                (scope, scroll)
            });
            state.read(cx).clone()
        });
        let spacer = || div().flex_1().min_h(px(0.));
        self.style
            .apply(div())
            .id(self.id)
            .size_full()
            .overflow_y_scroll()
            .when_some(recovery.as_ref(), |el, (_, scroll)| {
                el.track_scroll(scroll).py(px(4.))
            })
            .flex()
            .flex_col()
            .items_center()
            .when(self.search, |el| el.pb(px(15.)))
            .px(px(20.))
            .text_center()
            .text_color(rgba(if night { 0xffffff90 } else { 0x00000090 }))
            .child(spacer())
            .when(self.search, |el| {
                el.child(magnifier(
                    35.,
                    rgba(if night { 0xffffff66 } else { 0x00000040 }).into(),
                ))
            })
            .child(
                div()
                    .flex_none()
                    .max_w_full()
                    .when(self.search, |el| {
                        el.mt(px(26.)).font_weight(FontWeight::BOLD)
                    })
                    .child(crate::GlassText::new("title", self.title)),
            )
            .when_some(self.description, |el, text| {
                el.child(
                    div().flex_none().max_w_full().mt(px(6.)).child(
                        div()
                            .max_w(self.style.font_size * 24.)
                            .child(crate::GlassText::new("description", text)),
                    ),
                )
            })
            .when_some(self.action, |el, action| {
                let mut row = div().flex_none().max_w_full().mt(px(18.));
                if let Some((scope, _)) = &recovery {
                    row = row.track_focus(scope);
                }
                el.child(row.child(action))
            })
            .child(spacer())
    }
}

fn dark(w: &Window) -> bool {
    matches!(
        w.appearance(),
        WindowAppearance::Dark | WindowAppearance::VibrantDark
    )
}

/// Layout belongs to the current render, never to the retained editor.
#[derive(Clone, Copy)]
pub(crate) struct SearchSlot {
    pub width: gpui::Pixels,
    pub height: gpui::Pixels,
    pub material: crate::toolbar::ToolbarMaterial,
}

impl Render for GlassSearch {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        self.content(w, cx, None)
    }
}

impl GlassSearch {
    pub(crate) fn content(
        &mut self,
        w: &mut Window,
        cx: &mut Context<Self>,
        slot: Option<SearchSlot>,
    ) -> gpui::Div {
        let night = dark(w);
        let active = self.focus.is_focused(w);
        // A host can assign focus before GPUI installs the focus listener.
        // Use the same handle as the ring and input handler, then notify
        // hosts that reserve extra space for scopes after this draw.
        if active && !self.presented && w.is_window_active() {
            self.presented = true;
            cx.defer_in(w, |_, _, cx| cx.notify());
        }
        let height = slot.map_or(px(36.), |s| s.height);
        let width = slot.map_or(px(280.), |s| s.width);
        let compact = width < px(112.);
        let surface = match slot {
            Some(s) => s.material.face(height),
            None => GlassSurface::new(GlassMaterial::Regular, height * 0.5),
        };
        let text = rgba(if night { 0xffffffee } else { 0x000000dd });
        let hint = rgba(if night { 0xffffff90 } else { 0x00000080 });
        let empty = self.query().is_empty();
        let label = self.editor.line(
            &self.layout,
            &self.focus,
            &self.appearance,
            false,
            active,
            cx.entity(),
        );
        let field = div()
            .id("query")
            .relative()
            .flex()
            .items_center()
            .w_full()
            .h(height)
            .rounded_full()
            .px(width.min(px(48.)) * 0.25)
            .gap(if compact { px(4.) } else { px(9.) })
            .cursor_text()
            .when(!cfg!(gpui_accesskit) || self.cursor.is_none(), |el| {
                el.track_focus(&self.focus)
                    .map(|el| self.editor.with_commands(el, cx, Self::edit))
                    .on_key_down(cx.listener(Self::key))
            })
            .on_mouse_down(
                MouseButton::Left,
                cx.listener(|s, e: &MouseDownEvent, w, cx| {
                    s.present(w, cx);
                    s.cursor = None;
                    s.dragging = e.click_count == 1;
                    if let Some(i) = s.editor.pointer_index(&s.layout, e.position, false) {
                        s.editor.pointer(i, e.click_count, e.modifiers.shift, false);
                    }
                    cx.notify();
                }),
            )
            .on_mouse_move(cx.listener(|s, e: &MouseMoveEvent, _, cx| {
                if s.dragging
                    && e.pressed_button == Some(MouseButton::Left)
                    && let Some(i) = s.editor.pointer_index(&s.layout, e.position, false)
                {
                    s.editor.head = i;
                    cx.notify();
                }
            }))
            .on_mouse_up(
                MouseButton::Left,
                cx.listener(|s, _, _, _| s.dragging = false),
            )
            .on_mouse_up_out(
                MouseButton::Left,
                cx.listener(|s, _, _, _| s.dragging = false),
            )
            .child(surface)
            .when(active && self.appearance.focus_ring, |d| {
                d.child(
                    div()
                        .absolute()
                        .inset(px(-3.))
                        .rounded_full()
                        .border_color(rgba(0x287aff88))
                        .border(px(3.)),
                )
            })
            .when(!compact, |d| d.child(magnifier(13., hint.into())))
            .child(
                div()
                    .flex_1()
                    .min_w(px(0.))
                    .relative()
                    .h(height)
                    .flex()
                    .items_center()
                    .child(div().w_full().h(px(19.)).overflow_hidden().child(label))
                    .child(self.contact.layer(
                        cx.weak_entity(),
                        &self.editor,
                        &self.layout,
                        active,
                    )),
            )
            .when(!empty && width >= px(72.), |d| {
                d.child(
                    div()
                        .id("clear")
                        .flex_none()
                        .size(px(14.))
                        .rounded_full()
                        .flex()
                        .items_center()
                        .justify_center()
                        .bg(hint)
                        .text_color(rgb(if night { 0x272727 } else { 0xffffff }))
                        .cursor_default()
                        .on_click(cx.listener(|s, _, w, cx| {
                            focus(&s.focus, w, cx);
                            s.set_query("", cx);
                        }))
                        .child("×"),
                )
            });
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let field = field.child(mac::element(self, None, self.appearance.prompt.clone(), cx));
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let field = {
            use crate::windows_access::*;
            let mut node = Node::new(Role::SearchInput);
            node.set_label(self.appearance.prompt.as_ref());
            node.add_action(Action::Focus);
            let id = node_id(&self.focus, w, cx);
            let node = self
                .editor
                .describe_windows_text(node, id, self.layout.clone(), false);
            let owner = cx.weak_entity();
            field.child(control_with_node(
                Some(id),
                None,
                node,
                self.cursor.is_none().then(|| self.focus.clone()),
                move |req, w, cx| match (req.action, req.data) {
                    (Action::Focus, _) => {
                        let _ = owner.update(cx, |search, cx| search.present(w, cx));
                    }
                    (Action::SetTextSelection, Some(ActionData::SetTextSelection(range))) => {
                        let _ = owner.update(cx, |search, cx| {
                            if search.editor.select_windows_text(range) {
                                search.contact.interrupt();
                                cx.notify();
                            }
                        });
                    }
                    (Action::SetValue, Some(ActionData::Value(text))) => {
                        let _ = owner.update(cx, |search, cx| {
                            search.editor.replace_windows_value(&text);
                            search.refresh(cx);
                        });
                    }
                    _ => {}
                },
            ))
        };
        #[cfg(gpui_accesskit)]
        let field = field
            .role(gpui::Role::SearchInput)
            .aria_label(self.appearance.prompt.clone())
            .when(w.is_a11y_active(), |field| {
                let owner = cx.weak_entity();
                self.editor.accessible(
                    field,
                    self.layout.clone(),
                    w.scale_factor(),
                    move |text, anchor, head, cx| {
                        let _ = owner.update(cx, |search, cx| {
                            if search.editor.apply_selection(text, anchor, head) {
                                search.contact.interrupt();
                                cx.notify();
                            }
                        });
                    },
                )
            })
            .aria_expanded(!self.options.is_empty());
        let mut view = GlassTextStyle::BODY
            .metrics(div())
            .relative()
            .w_full()
            .text_color(text);
        view = if slot.is_some() {
            view.child(field)
        } else {
            view.child(
                div()
                    .h(px(52.))
                    .w_full()
                    .pr(px(8.))
                    .flex()
                    .items_center()
                    .justify_end()
                    .child(div().relative().w(px(280.)).max_w_full().child(field)),
            )
        };
        let mut scopes = None;
        if self.presented && !self.scopes.is_empty() {
            let mut row = GlassTextStyle::SUBHEADLINE
                .metrics(div())
                .id("search-scopes")
                .flex()
                .items_center()
                .h(px(36.))
                .px(px(8.))
                .gap(px(4.));
            for (i, title) in self.scopes.iter().enumerate() {
                let selected = i == self.scope;
                let chip = div()
                    .id(("scope", i))
                    .h(px(20.))
                    .flex()
                    .items_center()
                    .justify_center()
                    .min_w(px(34.))
                    .px(px(9.))
                    .rounded(px(5.))
                    .when(selected, |d| {
                        d.bg(rgba(if night { 0xffffff20 } else { 0x00000020 }))
                    })
                    .when(!selected, |d| d.text_color(hint));
                row = row.child(self.choice(chip, Choice::Scope(i), title, cx));
            }
            if slot.is_some() {
                scopes = Some(row.flex_wrap().h_auto().py(px(4.)));
            } else {
                view = view.child(row);
            }
        }
        if !self.options.is_empty() || scopes.is_some() {
            let mut menu = div()
                .id("search-options")
                .children(scopes)
                .p(px(6.))
                .rounded(px(14.))
                .shadow_md()
                .occlude()
                .bg(rgb(if night { 0x383838 } else { 0xfafafa }));
            for (i, option) in self.options.iter().enumerate() {
                let selected = self.cursor == Some(Choice::Completion(i));
                let item = div()
                    // A pending press belongs to both the slot and its value.
                    // A provider refresh must not pass it to a new occupant.
                    .id((option.clone(), i))
                    .overflow_hidden()
                    .whitespace_nowrap()
                    .flex()
                    .items_center()
                    .px(px(8.))
                    .h(px(24.))
                    .rounded(px(7.))
                    // Keep the same minimum white-text contrast as Web suggestions.
                    .when(selected, |d| d.bg(rgb(0x0071e3)).text_color(rgb(0xffffff)))
                    // A stationary pointer may sit over a new result after a
                    // scope change. Blue belongs to the Return target only.
                    .when(!selected, |d| {
                        d.hover(|d| d.bg(rgba(if night { 0xffffff18 } else { 0x0000000c })))
                    });
                menu = menu.child(self.choice(item, Choice::Completion(i), option, cx));
            }
            view = if slot.is_some() {
                // Paint and hit-test above the content below the toolbar. Keep
                // room for the field even when several scope rows wrap.
                let viewport = w.viewport_size();
                let width = width
                    .clamp(px(160.), px(296.))
                    .min((viewport.width - px(8.)).max(px(0.)));
                let panel = menu
                    .track_scroll(&self.popup_scroll)
                    .w(width)
                    .max_h((viewport.height - height - px(20.)).max(px(0.)))
                    .overflow_y_scroll();
                let popup = gpui::anchored()
                    .offset(point(px(0.), height + px(5.)))
                    .snap_to_window_with_margin(px(4.))
                    .child(panel);
                view.child(
                    div()
                        .absolute()
                        .top_0()
                        .left_0()
                        .child(gpui::deferred(popup).with_priority(1)),
                )
            } else {
                view.child(
                    menu.absolute()
                        .right_0()
                        .top(px(46.))
                        .w(px(296.))
                        .max_w_full(),
                )
            };
        }
        view
    }
}
