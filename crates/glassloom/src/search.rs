//! A single-line platform input handler and a keyboard-driven search toolbar.
use crate::editor::{Editor, Layout, impl_input};
use crate::{GlassMaterial, GlassSurface, focus::focus};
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

type Suggestions = Box<dyn Fn(&str, usize) -> Vec<SharedString>>;
/// Keep this entity alive between renders. Observe it for query and scope changes,
/// and subscribe to [GlassSearchSubmit] for explicit submissions.
pub struct GlassSearch {
    prompt: SharedString,
    focus: FocusHandle,
    editor: Editor,
    layout: Layout,
    dragging: bool,
    presented: bool,
    scopes: Vec<SharedString>,
    scope: usize,
    provider: Option<Suggestions>,
    options: Vec<SharedString>,
    selected: Option<usize>,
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
            s.dragging = false;
            s.editor.break_group();
            s.close_options();
            w.refresh();
            cx.notify();
        })
        .detach();
        Self {
            prompt: prompt.into(),
            focus,
            editor: Editor::new(false),
            layout: Default::default(),
            dragging: false,
            presented: false,
            scopes: Vec::new(),
            scope: 0,
            provider: None,
            options: Vec::new(),
            selected: None,
        }
    }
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
    pub fn query(&self) -> &str {
        &self.editor.text
    }
    pub fn scope(&self) -> usize {
        self.scope
    }
    pub fn is_presented(&self) -> bool {
        self.presented
    }
    pub fn set_query(&mut self, text: &str, cx: &mut Context<Self>) {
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
        self.selected = None;
    }
    /// Recompute suggestions after a change in the host's data.
    pub fn refresh(&mut self, cx: &mut Context<Self>) {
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
        if let Some(i) = self.selected {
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
    fn key(&mut self, event: &KeyDownEvent, w: &mut Window, cx: &mut Context<Self>) {
        if self.editor.marked.is_some() {
            return;
        }
        let key = event.keystroke.key.as_str();
        let mods = event.keystroke.modifiers;
        if self.editor.history_key(key, &mods) {
            self.refresh(cx);
            w.prevent_default();
        } else if self.editor.word_key(key, &mods, false) {
            if matches!(key, "delete" | "backspace") {
                self.refresh(cx);
            }
            w.prevent_default();
        } else if mods.platform || mods.control {
            if key != "a" {
                return;
            }
            self.editor.select(0..self.editor.text.len());
        } else if mods.alt {
            return;
        } else {
            match key {
                "up" | "down" if !self.options.is_empty() => {
                    let last = self.options.len() - 1;
                    self.selected = match (key, self.selected) {
                        ("down", Some(i)) => Some((i + 1).min(last)),
                        ("down", None) => Some(0),
                        (_, Some(i)) => i.checked_sub(1),
                        _ => Some(last),
                    };
                }
                "enter" => {
                    if !event.is_held {
                        self.submit(cx);
                    }
                }
                "escape" => {
                    if !self.options.is_empty() {
                        self.close_options();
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
                "left" | "right" => self.editor.step(key == "right", mods.shift),
                "backspace" | "delete" => {
                    self.editor.delete(key == "delete");
                    self.refresh(cx);
                }
                _ => return,
            }
        }
        cx.stop_propagation();
        cx.notify();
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

/// The search variant of a content-unavailable view. Mount it in a bounded result area.
#[derive(IntoElement)]
pub struct GlassContentUnavailableView {
    title: SharedString,
    description: SharedString,
}

impl GlassContentUnavailableView {
    pub fn search(query: &str) -> Self {
        Self {
            title: format!("No Results for “{query}”").into(),
            description: "Check the spelling or try a new search.".into(),
        }
    }
    pub fn description(mut self, value: impl Into<SharedString>) -> Self {
        self.description = value.into();
        self
    }
}

impl RenderOnce for GlassContentUnavailableView {
    fn render(self, w: &mut Window, _: &mut App) -> impl IntoElement {
        let night = dark(w);
        div()
            .size_full()
            .flex()
            .flex_col()
            .justify_center()
            .items_center()
            .pb(px(15.))
            .text_center()
            .text_color(rgba(if night { 0xffffff90 } else { 0x00000080 }))
            .text_size(px(15.))
            .line_height(px(19.))
            .child(magnifier(
                35.,
                rgba(if night { 0xffffff66 } else { 0x00000040 }).into(),
            ))
            .child(
                div()
                    .mt(px(26.))
                    .font_weight(FontWeight::BOLD)
                    .child(self.title),
            )
            .child(div().mt(px(6.)).child(self.description))
    }
}

fn dark(w: &Window) -> bool {
    matches!(
        w.appearance(),
        WindowAppearance::Dark | WindowAppearance::VibrantDark
    )
}

impl Render for GlassSearch {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let night = dark(w);
        let active = self.focus.is_focused(w);
        let text = rgba(if night { 0xffffffee } else { 0x000000dd });
        let hint = rgba(if night { 0xffffff90 } else { 0x00000080 });
        let empty = self.query().is_empty();
        let label = self.editor.line(
            &self.layout,
            &self.focus,
            &self.prompt,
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
            .h(px(36.))
            .rounded_full()
            .px(px(12.))
            .gap(px(9.))
            .cursor_text()
            .track_focus(&self.focus)
            .on_key_down(cx.listener(Self::key))
            .on_mouse_down(
                MouseButton::Left,
                cx.listener(|s, e: &MouseDownEvent, w, cx| {
                    s.present(w, cx);
                    s.dragging = e.click_count == 1;
                    if let Some(i) = s.editor.index(&s.layout, e.position, false) {
                        s.editor.pointer(i, e.click_count, e.modifiers.shift, false);
                    }
                    cx.notify();
                }),
            )
            .on_mouse_move(cx.listener(|s, e: &MouseMoveEvent, _, cx| {
                if s.dragging
                    && e.pressed_button == Some(MouseButton::Left)
                    && let Some(i) = s.editor.index(&s.layout, e.position, false)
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
            .child(
                canvas(
                    |_, _, _| (),
                    move |b, _, w, _| {
                        GlassSurface::new(GlassMaterial::Regular, px(18.)).paint(b, w)
                    },
                )
                .absolute()
                .inset_0(),
            )
            .when(active, |d| {
                d.child(
                    div()
                        .absolute()
                        .inset(px(-3.))
                        .rounded_full()
                        .border_color(rgba(0x287aff88))
                        .border(px(3.)),
                )
            })
            .child(magnifier(13., hint.into()))
            .child(
                div()
                    .flex_1()
                    .min_w(px(0.))
                    .h(px(19.))
                    .overflow_hidden()
                    .child(label),
            )
            .when(!empty, |d| {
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
        #[cfg(target_os = "windows")]
        let field = {
            use crate::windows_access::*;
            let mut node = Node::new(Role::SearchInput);
            node.set_label(self.prompt.as_ref());
            node.add_action(Action::Focus);
            let id = node_id(&self.focus, w, cx);
            let run = self
                .editor
                .describe_windows_text(&mut node, id, self.layout.clone());
            let owner = cx.weak_entity();
            field.child(run).child(control(
                Some(id),
                None,
                node,
                Some(self.focus.clone()),
                move |req, w, cx| match (req.action, req.data) {
                    (Action::Focus, _) => {
                        let _ = owner.update(cx, |search, cx| search.present(w, cx));
                    }
                    (Action::SetTextSelection, Some(ActionData::SetTextSelection(range))) => {
                        let _ = owner.update(cx, |search, cx| {
                            if search.editor.select_windows_text(range) {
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
            .aria_label(self.prompt.clone())
            .when(w.is_a11y_active(), |field| {
                let owner = cx.weak_entity();
                self.editor
                    .accessible(field, move |text, anchor, head, cx| {
                        let _ = owner.update(cx, |search, cx| {
                            if search.editor.apply_selection(text, anchor, head) {
                                cx.notify();
                            }
                        });
                    })
            })
            .aria_expanded(!self.options.is_empty());
        let mut view = div()
            .relative()
            .w_full()
            .text_size(px(13.))
            .line_height(px(16.))
            .text_color(text)
            .child(
                div()
                    .h(px(52.))
                    .w_full()
                    .pr(px(8.))
                    .flex()
                    .items_center()
                    .justify_end()
                    .child(div().relative().w(px(280.)).max_w_full().child(field)),
            );
        if self.presented && !self.scopes.is_empty() {
            let mut row = div()
                .flex()
                .items_center()
                .h(px(36.))
                .px(px(8.))
                .gap(px(4.))
                .text_size(px(11.));
            for (i, title) in self.scopes.iter().enumerate() {
                let selected = i == self.scope;
                row = row.child(
                    div()
                        .id(("scope", i))
                        .h(px(20.))
                        .flex()
                        .items_center()
                        .justify_center()
                        .min_w(px(34.))
                        .px(px(9.))
                        .rounded(px(5.))
                        .when(selected, |d| {
                            d.bg(rgba(if night { 0xffffff24 } else { 0x00000020 }))
                        })
                        .when(!selected, |d| d.text_color(hint))
                        .on_click(cx.listener(move |s, _, w, cx| {
                            focus(&s.focus, w, cx);
                            s.scope = i;
                            s.refresh(cx);
                        }))
                        .child(title.clone()),
                );
            }
            view = view.child(row);
        }
        if !self.options.is_empty() {
            let mut menu = div()
                .absolute()
                .right_0()
                .top(px(46.))
                .w(px(296.))
                .max_w_full()
                .p(px(6.))
                .rounded(px(14.))
                .shadow_md()
                .occlude()
                .bg(rgb(if night { 0x383838 } else { 0xfafafa }));
            for (i, option) in self.options.iter().enumerate() {
                let selected = self.selected == Some(i);
                let item = div()
                    .id(("completion", i))
                    .flex()
                    .items_center()
                    .px(px(8.))
                    .h(px(24.))
                    .rounded(px(7.))
                    .when(selected, |d| d.bg(rgb(0x007aff)).text_color(rgb(0xffffff)))
                    .hover(|d| d.bg(rgb(0x007aff)).text_color(rgb(0xffffff)))
                    .on_click(cx.listener(move |s, _, w, cx| {
                        if i < s.options.len() {
                            focus(&s.focus, w, cx);
                            s.selected = Some(i);
                            s.submit(cx);
                        }
                    }))
                    .child(option.clone());
                menu = menu.child(item);
            }
            view = view.child(menu);
        }
        view
    }
}
