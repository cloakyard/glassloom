//! Controlled navigation. Keep path and selection in the host, outside transient views.
use crate::{GlassButton, GlassButtonSize};
use gpui::{
    AnyElement, App, Div, ElementId, FocusHandle, Pixels, SharedString, Window, WindowAppearance,
    div, linear_color_stop, linear_gradient, prelude::*, px, rgb, rgba,
};
use std::rc::Rc;

/// A typed path above an implicit root. Repeated destinations are valid.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct GlassNavigationStack<Route> {
    path: Vec<Route>,
}

impl<R> Default for GlassNavigationStack<R> {
    fn default() -> Self {
        Self::new()
    }
}

impl<R> GlassNavigationStack<R> {
    pub fn new() -> Self {
        Self { path: Vec::new() }
    }
    pub fn path(&self) -> &[R] {
        &self.path
    }
    pub fn current(&self) -> Option<&R> {
        self.path.last()
    }
    pub fn push(&mut self, route: R) {
        self.path.push(route);
    }
    pub fn pop(&mut self) -> Option<R> {
        self.path.pop()
    }
    /// Return the previous path for restoration, without cloning its routes.
    pub fn replace(&mut self, path: Vec<R>) -> Vec<R> {
        std::mem::replace(&mut self.path, path)
    }
    pub fn pop_to_root(&mut self) -> Vec<R> {
        self.replace(Vec::new())
    }
    /// Build only the visible destination. The root receives `None`.
    pub fn destination<E: IntoElement>(&self, render: impl FnOnce(Option<&R>) -> E) -> Div {
        div().size_full().child(render(self.current()))
    }
}

/// A regular glass button that delivers a route on successful activation.
#[derive(IntoElement)]
pub struct GlassNavigationLink(GlassButton);

impl GlassNavigationLink {
    pub fn new<R: Clone + 'static>(
        id: impl Into<ElementId>,
        title: impl Into<SharedString>,
        route: R,
        open: impl Fn(R, &mut Window, &mut App) + 'static,
    ) -> Self {
        Self(
            GlassButton::new(id, title, move |w, cx| open(route.clone(), w, cx))
                .control_size(GlassButtonSize::Regular)
                .recover_after_activation(),
        )
    }
    pub fn disabled(self, value: bool) -> Self {
        Self(self.0.disabled(value))
    }
    pub fn track_focus(self, focus: &FocusHandle) -> Self {
        Self(self.0.track_focus(focus))
    }
}

impl RenderOnce for GlassNavigationLink {
    fn render(self, _: &mut Window, _: &mut App) -> impl IntoElement {
        self.0
    }
}

/// Two columns with host-controlled visibility. Width includes the divider.
#[derive(IntoElement)]
pub struct GlassNavigationSplitView {
    sidebar: AnyElement,
    detail: AnyElement,
    width: Pixels,
    detail_only: bool,
}

impl GlassNavigationSplitView {
    pub fn new(sidebar: impl IntoElement, detail: impl IntoElement) -> Self {
        Self {
            sidebar: sidebar.into_any_element(),
            detail: detail.into_any_element(),
            width: px(176.),
            detail_only: false,
        }
    }
    pub fn sidebar_width(mut self, width: Pixels) -> Self {
        self.width = width.max(px(0.));
        self
    }
    pub fn detail_only(mut self, value: bool) -> Self {
        self.detail_only = value;
        self
    }
}

impl RenderOnce for GlassNavigationSplitView {
    fn render(self, window: &mut Window, _: &mut App) -> impl IntoElement {
        let line = if dark(window) { 0xffffff15 } else { 0x0000000a };
        div()
            .size_full()
            .flex()
            .overflow_hidden()
            .when(!self.detail_only && self.width > px(0.), |d| {
                d.child(
                    div()
                        .relative()
                        .flex_none()
                        .w(self.width)
                        .h_full()
                        .overflow_hidden()
                        .child(self.sidebar)
                        .child(
                            div()
                                .absolute()
                                .right_0()
                                .top_0()
                                .bottom_0()
                                .w(px(1.))
                                .bg(rgba(line)),
                        ),
                )
            })
            .child(
                div()
                    .relative()
                    .flex_1()
                    .min_w(px(0.))
                    .h_full()
                    .overflow_hidden()
                    .child(self.detail),
            )
    }
}

fn dark(w: &Window) -> bool {
    matches!(
        w.appearance(),
        WindowAppearance::Dark | WindowAppearance::VibrantDark
    )
}

/// A stable selection key, a text label and a lazy destination.
pub struct GlassTab<K> {
    key: K,
    title: SharedString,
    build: Box<dyn FnOnce() -> AnyElement>,
}

impl<K> GlassTab<K> {
    pub fn new<E: IntoElement>(
        key: K,
        title: impl Into<SharedString>,
        build: impl FnOnce() -> E + 'static,
    ) -> Self {
        Self {
            key,
            title: title.into(),
            build: Box::new(move || build().into_any_element()),
        }
    }
}

type Select<K> = Rc<dyn Fn(K, &mut Window, &mut App)>;

/// Centered desktop tabs. The first occurrence of each key wins. An absent
/// selection leaves the body empty until the host supplies a valid key.
#[derive(IntoElement)]
pub struct GlassTabView<K: Eq + Clone + Into<ElementId> + 'static> {
    id: ElementId,
    selected: K,
    tabs: Vec<GlassTab<K>>,
    select: Select<K>,
}

impl<K: Eq + Clone + Into<ElementId> + 'static> GlassTabView<K> {
    pub fn new(
        id: impl Into<ElementId>,
        selected: K,
        select: impl Fn(K, &mut Window, &mut App) + 'static,
    ) -> Self {
        Self {
            id: id.into(),
            selected,
            tabs: Vec::new(),
            select: Rc::new(select),
        }
    }

    pub fn tab(mut self, tab: GlassTab<K>) -> Self {
        if !self.tabs.iter().any(|other| other.key == tab.key) {
            self.tabs.push(tab);
        }
        self
    }
}

impl<K: Eq + Clone + Into<ElementId> + 'static> RenderOnce for GlassTabView<K> {
    fn render(self, w: &mut Window, _cx: &mut App) -> impl IntoElement {
        let night = dark(w);
        let mut body = div()
            .absolute()
            .top(px(27.))
            .bottom(px(3.))
            .left(px(3.))
            .right(px(3.))
            .overflow_hidden();
        let bar = div()
            .flex()
            .h(px(23.))
            .p(px(1.))
            .rounded(px(6.))
            .text_size(px(13.))
            .line_height(px(16.))
            .text_color(rgba(if night { 0xffffffdf } else { 0x000000d9 }))
            .bg(rgb(if night { 0x393939 } else { 0xdedede }));
        #[cfg(gpui_accesskit)]
        let bar = bar.id("tab-list").role(gpui::Role::TabList);
        #[cfg(target_os = "windows")]
        let group_id = crate::windows_access::node_id(self.id.clone(), w, _cx);
        #[cfg(target_os = "windows")]
        let bar = {
            use crate::windows_access::{Node, Role, control};
            bar.relative().child(control(
                Some(group_id),
                None,
                Node::new(Role::TabList),
                None,
                |_, _, _| {},
            ))
        };
        let mut bar = bar;
        for tab in self.tabs {
            let selected = tab.key == self.selected;
            if selected {
                body = body.child((tab.build)());
            }
            let select = self.select.clone();
            let key = tab.key;
            let pointer_key = key.clone();
            let item = div()
                .id(key.clone())
                .flex()
                .items_center()
                .justify_center()
                .min_w(px(71.))
                .px(px(12.))
                .h_full()
                .rounded(px(5.))
                .border_1()
                .border_color(rgba(0))
                .when(selected, |d| {
                    let (top, bottom) = if night {
                        (0x515151, 0x595959)
                    } else {
                        (0xeeeeee, 0xeaeaea)
                    };
                    d.bg(linear_gradient(
                        180.,
                        linear_color_stop(rgb(top), 0.),
                        linear_color_stop(rgb(bottom), 1.),
                    ))
                    .border_color(rgba(if night { 0xffffff26 } else { 0x00000024 }))
                    .shadow_sm()
                })
                .when(!selected, |d| {
                    d.hover(|h| h.bg(rgba(0x80808018)))
                        .on_click(move |_, w, cx| select(pointer_key.clone(), w, cx))
                });
            #[cfg(gpui_accesskit)]
            let item = item
                .role(gpui::Role::Tab)
                .aria_selected(selected)
                .aria_label(tab.title.clone());
            #[cfg(target_os = "windows")]
            let item = {
                use crate::windows_access::{Action, Node, Role, control};
                let mut node = Node::new(Role::Tab);
                node.set_label(tab.title.to_string());
                node.set_selected(selected);
                node.add_action(Action::Click);
                let select = self.select.clone();
                item.relative().child(control(
                    None,
                    Some(group_id),
                    node,
                    None,
                    move |request, w, cx| {
                        if request.action == Action::Click && !selected {
                            select(key.clone(), w, cx);
                        }
                    },
                ))
            };
            bar = bar.child(item.child(tab.title));
        }
        div()
            .id(self.id)
            .relative()
            .size_full()
            .overflow_hidden()
            .child(
                div()
                    .absolute()
                    .top(px(10.))
                    .bottom_0()
                    .left_0()
                    .right_0()
                    .rounded(px(6.))
                    .border_1()
                    .border_color(rgba(if night { 0xffffff17 } else { 0x00000007 }))
                    .bg(rgba(if night { 0xffffff08 } else { 0x00000007 })),
            )
            .child(body)
            .child(
                div()
                    .absolute()
                    .top_0()
                    .w_full()
                    .flex()
                    .justify_center()
                    .child(bar),
            )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn repeated_routes_and_replacement_do_not_need_clone_or_default() {
        #[derive(Debug, PartialEq)]
        struct Route(u32);
        let mut stack = GlassNavigationStack::default();
        stack.push(Route(1));
        stack.push(Route(1));
        assert_eq!(stack.pop(), Some(Route(1)));
        assert_eq!(stack.replace(vec![Route(2), Route(3)]), [Route(1)]);
        assert_eq!(stack.current(), Some(&Route(3)));
        assert_eq!(stack.pop_to_root(), [Route(2), Route(3)]);
        assert_eq!(stack.pop(), None);
        stack.destination(|route| {
            assert!(route.is_none());
            div()
        });
    }

    #[test]
    fn tab_identity_is_independent_of_title_and_position() {
        let tabs = GlassTabView::new("tabs", 9usize, |_, _, _| unreachable!())
            .tab(GlassTab::new(7, "Shared", div))
            .tab(GlassTab::new(9, "Shared", div))
            .tab(GlassTab::new(9, "Duplicate", || -> Div { panic!() }));
        assert_eq!(tabs.tabs.len(), 2);
        assert_eq!(tabs.tabs[1].title.as_ref(), "Shared");
        assert_eq!(tabs.tabs[1].key, tabs.selected);
    }
}
