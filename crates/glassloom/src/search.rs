//! A single-line platform input handler and a keyboard-driven search toolbar.
use crate::{GlassMaterial, GlassSurface, focus::focus};
use gpui::{
    App, Bounds, Context, ElementInputHandler, EntityInputHandler, EventEmitter, FocusHandle,
    Focusable, FontWeight, KeyDownEvent, MouseButton, MouseDownEvent, PathBuilder, Pixels, Point,
    Render, ShapedLine, SharedString, UTF16Selection, Window, WindowAppearance, canvas, div, fill,
    point, prelude::*, px, rgb, rgba, size,
};
use std::{cell::RefCell, ops::Range, rc::Rc};

/// One intentional submission, after any highlighted completion has replaced the query.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct GlassSearchSubmit {
    pub query: String,
    pub scope: usize,
}

#[derive(Default)]
struct Editor {
    text: String,
    anchor: usize,
    head: usize,
    marked: Option<Range<usize>>,
}

fn byte(text: &str, units: usize) -> usize {
    let mut offset = 0;
    for (i, c) in text.char_indices() {
        if offset >= units {
            return i;
        }
        offset += c.len_utf16();
    }
    text.len()
}

impl Editor {
    fn selection(&self) -> Range<usize> {
        self.head.min(self.anchor)..self.head.max(self.anchor)
    }
    fn bytes(&self, range: Range<usize>) -> Range<usize> {
        byte(&self.text, range.start)..byte(&self.text, range.end.max(range.start))
    }
    fn units(&self, range: Range<usize>) -> Range<usize> {
        let start = self.text[..range.start].encode_utf16().count();
        start..start + self.text[range].encode_utf16().count()
    }
    fn select(&mut self, range: Range<usize>) {
        self.anchor = range.start;
        self.head = range.end;
    }
    fn replace(
        &mut self,
        range: Option<Range<usize>>,
        value: &str,
        marking: bool,
        relative: Option<Range<usize>>,
    ) {
        let target = range
            .map(|r| self.bytes(r))
            .or_else(|| self.marked.take())
            .unwrap_or_else(|| self.selection());
        let value = value.replace(['\r', '\n', '\t'], " ");
        let start = target.start;
        let end = start + value.len();
        self.text.replace_range(target, &value);
        self.marked = (marking && !value.is_empty()).then_some(start..end);
        self.select(match relative {
            Some(r) => start + byte(&value, r.start)..start + byte(&value, r.end.max(r.start)),
            None => end..end,
        });
    }
    fn step(&mut self, right: bool, extend: bool) {
        let range = self.selection();
        self.head = if !range.is_empty() && !extend {
            if right { range.end } else { range.start }
        } else if right {
            self.head
                + self.text[self.head..]
                    .chars()
                    .next()
                    .map_or(0, char::len_utf8)
        } else {
            self.text[..self.head]
                .char_indices()
                .next_back()
                .map_or(0, |(i, _)| i)
        };
        if !extend {
            self.anchor = self.head;
        }
    }
}

type Suggestions = Box<dyn Fn(&str, usize) -> Vec<SharedString>>;
type Layout = Rc<RefCell<Option<(Bounds<Pixels>, ShapedLine)>>>;

/// Keep this entity alive between renders. Observe it for query and scope changes,
/// and subscribe to [GlassSearchSubmit] for explicit submissions.
pub struct GlassSearch {
    prompt: SharedString,
    focus: FocusHandle,
    editor: Editor,
    layout: Layout,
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
        cx.on_focus(&focus, w, |s, _, cx| {
            s.presented = true;
            cx.notify();
        })
        .detach();
        cx.on_blur(&focus, w, |s, w, cx| {
            s.presented = false;
            s.close_options();
            w.refresh();
            cx.notify();
        })
        .detach();
        Self {
            prompt: prompt.into(),
            focus,
            editor: Editor::default(),
            layout: Default::default(),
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
        self.editor = Editor::default();
        self.editor.replace(None, text, false, None);
        self.close_options();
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
        if mods.platform || mods.control {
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
                    if self.editor.selection().is_empty() {
                        self.editor.step(key == "delete", true);
                    }
                    self.editor.replace(None, "", false, None);
                    self.refresh(cx);
                }
                _ => return,
            }
        }
        cx.stop_propagation();
        cx.notify();
    }
    fn index(&self, point: Point<Pixels>) -> Option<usize> {
        let layout = self.layout.borrow();
        let (bounds, line) = layout.as_ref()?;
        // The last painted line may still describe the preceding edit.
        let i = line.closest_index_for_x(point.x - bounds.left());
        Some(
            self.editor
                .text
                .floor_char_boundary(i.min(self.editor.text.len())),
        )
    }
}

impl EntityInputHandler for GlassSearch {
    fn text_for_range(
        &mut self,
        range: Range<usize>,
        actual: &mut Option<Range<usize>>,
        _: &mut Window,
        _: &mut Context<Self>,
    ) -> Option<String> {
        let r = self.editor.bytes(range);
        *actual = Some(self.editor.units(r.clone()));
        Some(self.editor.text[r].to_string())
    }
    fn selected_text_range(
        &mut self,
        _: bool,
        _: &mut Window,
        _: &mut Context<Self>,
    ) -> Option<UTF16Selection> {
        Some(UTF16Selection {
            range: self.editor.units(self.editor.selection()),
            reversed: self.editor.head < self.editor.anchor,
        })
    }
    fn marked_text_range(&self, _: &mut Window, _: &mut Context<Self>) -> Option<Range<usize>> {
        self.editor.marked.clone().map(|r| self.editor.units(r))
    }
    fn unmark_text(&mut self, _: &mut Window, cx: &mut Context<Self>) {
        self.editor.marked = None;
        self.refresh(cx);
    }
    fn replace_text_in_range(
        &mut self,
        range: Option<Range<usize>>,
        text: &str,
        _: &mut Window,
        cx: &mut Context<Self>,
    ) {
        self.editor.replace(range, text, false, None);
        self.refresh(cx);
    }
    fn replace_and_mark_text_in_range(
        &mut self,
        range: Option<Range<usize>>,
        text: &str,
        selection: Option<Range<usize>>,
        _: &mut Window,
        cx: &mut Context<Self>,
    ) {
        self.editor.replace(range, text, true, selection);
        self.refresh(cx);
    }
    fn bounds_for_range(
        &mut self,
        range: Range<usize>,
        _: Bounds<Pixels>,
        _: &mut Window,
        _: &mut Context<Self>,
    ) -> Option<Bounds<Pixels>> {
        let r = self.editor.bytes(range);
        let layout = self.layout.borrow();
        let (bounds, line) = layout.as_ref()?;
        let start = line.x_for_index(r.start);
        Some(Bounds::new(
            bounds.origin + point(start, px(0.)),
            size(
                (line.x_for_index(r.end) - start).max(px(1.)),
                bounds.size.height,
            ),
        ))
    }
    fn character_index_for_point(
        &mut self,
        p: Point<Pixels>,
        _: &mut Window,
        _: &mut Context<Self>,
    ) -> Option<usize> {
        self.index(p).map(|i| self.editor.units(i..i).start)
    }
}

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
        let owner = cx.entity();
        let layout = self.layout.clone();
        let focus_handle = self.focus.clone();
        let empty = self.query().is_empty();
        let display: SharedString = if empty {
            self.prompt.clone()
        } else {
            self.query().to_owned().into()
        };
        let selection = self.editor.selection();
        let head = self.editor.head;
        let marked = self.editor.marked.clone();
        let label = canvas(
            |_, _, _| (),
            move |bounds, _, w, cx| {
                let mut run = w.text_style().to_run(display.len());
                run.color = if empty { hint } else { text }.into();
                let line = w.text_system().shape_line(display, px(13.), &[run], None);
                let caret = line.x_for_index(head);
                let scroll = (caret - bounds.size.width + px(2.)).max(px(0.));
                let origin = bounds.origin - point(scroll, px(0.));
                let adjusted = Bounds::new(origin, bounds.size);
                w.handle_input(&focus_handle, ElementInputHandler::new(adjusted, owner), cx);
                let quad = |range: Range<usize>, y, h| {
                    let start = line.x_for_index(range.start);
                    Bounds::new(
                        origin + point(start, px(y)),
                        size((line.x_for_index(range.end) - start).max(px(1.5)), px(h)),
                    )
                };
                if active && !selection.is_empty() {
                    w.paint_quad(fill(quad(selection.clone(), 0., 19.), rgba(0x168aff58)));
                }
                #[cfg(gpui_accesskit)]
                let _ = line.paint(origin, px(19.), gpui::TextAlign::Left, None, w, cx);
                #[cfg(not(gpui_accesskit))]
                let _ = line.paint(origin, px(19.), w, cx);
                if active && selection.is_empty() {
                    w.paint_quad(fill(quad(selection, 2., 15.), rgb(0x007aff)));
                }
                if let Some(marked) = marked {
                    w.paint_quad(fill(quad(marked, 18., 1.), text));
                }
                *layout.borrow_mut() = Some((adjusted, line));
            },
        )
        .size_full();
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
                    focus(&s.focus, w, cx);
                    s.presented = true;
                    if let Some(i) = s.index(e.position) {
                        if e.click_count >= 2 {
                            s.editor.select(0..s.editor.text.len());
                        } else {
                            s.editor.select(i..i);
                        }
                    }
                    cx.notify();
                }),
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
        #[cfg(gpui_accesskit)]
        let field = field
            .role(gpui::Role::SearchInput)
            .aria_label(self.prompt.clone())
            .aria_value(self.query().to_owned())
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

#[cfg(test)]
mod tests {
    use super::*;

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
    fn composition_replaces_only_marked_text_and_tracks_relative_selection() {
        let mut e = Editor::default();
        e.replace(None, "xy", false, None);
        e.replace(Some(1..1), "え", true, Some(1..1));
        assert_eq!(e.marked, Some(1..4));
        e.replace(None, "🌏い", true, Some(2..3));
        assert_eq!(&e.text[e.selection()], "い");
        e.replace(None, "駅", false, None);
        assert_eq!(e.text, "x駅y");
        assert!(e.marked.is_none());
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
}
