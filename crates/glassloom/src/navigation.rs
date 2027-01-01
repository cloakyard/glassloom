//! Controlled navigation. Keep path and selection in the host, outside transient views.
use crate::{GlassButton, GlassButtonSize};
use gpui::{
    AnyElement, App, Div, ElementId, FocusHandle, Pixels, SharedString, Window, WindowAppearance,
    div, linear_color_stop, linear_gradient, prelude::*, px, rgb, rgba,
};
use std::rc::Rc;
#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
mod access;
mod columns;
mod dock;
mod elasticity;
mod lens;
mod metrics;
mod pressure;
mod search;
pub use columns::{GlassNavigationColumn, GlassNavigationSplitView, GlassNavigationVisibility};
pub use dock::{GlassTabAccessoryPlacement, GlassTabSection};
pub use elasticity::GlassTabElasticity;
pub use lens::{GlassTabDrag, GlassTabDragFrame, GlassTabLens, GlassTabMotion};
pub use metrics::{GlassTabBarLayout, GlassTabBarMetrics};
pub use pressure::{GlassNavigationPressure, GlassNavigationPressureFrame};
pub use search::{GlassTabSearch, GlassTabSearchFrame, GlassTabSearchStage, GlassTabSearchTarget};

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
pub struct GlassNavigationLink(GlassButton, Option<bool>);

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
            None,
        )
    }
    pub fn disabled(self, value: bool) -> Self {
        Self(self.0.disabled(value), self.1)
    }
    pub fn track_focus(self, focus: &FocusHandle) -> Self {
        Self(self.0.track_focus(focus), self.1)
    }

    /// Reserve a 44 pt minimum target for direct taps, or keep a compact
    /// link even under the application's touch presentation.
    pub fn touch_target(mut self, enabled: bool) -> Self {
        self.1 = Some(enabled);
        self
    }
}

impl RenderOnce for GlassNavigationLink {
    fn render(self, w: &mut Window, cx: &mut App) -> impl IntoElement {
        if crate::GlassControlPresentation::current(cx).enabled(self.1) {
            self.0.navigation_touch_target(w)
        } else {
            self.0
        }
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
    visible: bool,
}

impl<K> GlassTab<K> {
    /// A hidden tab contributes neither a destination nor a keyboard stop.
    pub fn visible(mut self, visible: bool) -> Self {
        self.visible = visible;
        self
    }

    pub fn new<E: IntoElement>(
        key: K,
        title: impl Into<SharedString>,
        build: impl FnOnce() -> E + 'static,
    ) -> Self {
        Self {
            key,
            title: title.into(),
            build: Box::new(move || build().into_any_element()),
            visible: true,
        }
    }
}

type Select<K> = Rc<dyn Fn(K, &mut Window, &mut App)>;

// A GPUI click may still arrive after the lens canceled a mouse drag.
// Keep keyboard, accessibility and promoted taps on the normal click path.
fn lens_owns_click(event: &gpui::ClickEvent, touch_tap: bool) -> bool {
    matches!(event, gpui::ClickEvent::Mouse(_)) && !touch_tap
}

/// Centered desktop tabs. The first occurrence of each key wins. An absent
/// selection leaves the body empty in the standard view. Adding sections or a
/// bottom accessory opts into the glass tab bar and its visible-key fallback.
#[derive(IntoElement)]
pub struct GlassTabView<K: Eq + Clone + Into<ElementId> + 'static> {
    id: ElementId,
    selected: K,
    tabs: Vec<GlassTab<K>>,
    select: Select<K>,
    dock: Option<dock::Dock>,
    lens: Option<GlassTabLens>,
    elasticity: GlassTabElasticity,
    motion: Option<GlassTabMotion>,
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
            dock: None,
            lens: None,
            elasticity: GlassTabElasticity::default(),
            motion: None,
        }
    }

    /// Use one optical profile for every input method. By default a mouse
    /// gets a compact lens and touch gets more clearance around the finger.
    /// Neither profile changes layout or hit targets.
    pub fn tab_lens(mut self, lens: GlassTabLens) -> Self {
        self.lens = Some(lens);
        self
    }

    /// Tune width changes and touch resistance without affecting the hit targets.
    pub fn tab_elasticity(mut self, elasticity: GlassTabElasticity) -> Self {
        self.elasticity = elasticity.resolved();
        self
    }

    /// Choose the response for the next press in either tab layout. A change
    /// during a drag leaves that gesture and its landing on their initial
    /// profile. Input routing, keyboard navigation and hit targets stay intact.
    /// Reduce Motion and an explicit zero lens duration take precedence.
    pub fn tab_motion(mut self, motion: GlassTabMotion) -> Self {
        self.motion = Some(motion);
        self
    }

    pub fn tab(mut self, tab: GlassTab<K>) -> Self {
        if tab.visible && !self.tabs.iter().any(|other| other.key == tab.key) {
            self.tabs.push(tab);
        }
        self
    }
}

impl<K: Eq + Clone + Into<ElementId> + 'static> RenderOnce for GlassTabView<K> {
    fn render(self, w: &mut Window, _cx: &mut App) -> impl IntoElement {
        if self.dock.is_some() {
            return self.render_dock(w, _cx).into_any_element();
        }
        let night = dark(w);
        let mut body = div()
            .absolute()
            .top(px(27.))
            .bottom(px(3.))
            .left(px(3.))
            .right(px(3.))
            .overflow_hidden();
        let landing = lens::Landing::Flat;
        let [top, bottom, ink] = landing.tones(night, 0.);
        let bar = div()
            .flex()
            .h(px(23.))
            .p(px(1.))
            .rounded(px(6.))
            .text_size(px(13.))
            .line_height(px(16.))
            .text_color(ink);
        #[cfg(gpui_accesskit)]
        let bar = bar.id("tab-list").role(gpui::Role::TabList);
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let group_id = crate::windows_access::node_id(self.id.clone(), w, _cx);
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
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
        let keys: Vec<_> = self.tabs.iter().map(|t| t.key.clone()).collect();
        let titles: Vec<_> = self
            .tabs
            .iter()
            .map(|t| (t.key.clone(), t.title.clone()))
            .collect();
        let current = keys.iter().position(|k| *k == self.selected);
        let lens = current.map(|current| lens::BarLens::new(&self, &keys, current, None, w, _cx));
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let tabs = access::Tabs::default();
        let moving = lens.as_ref().is_some_and(|lens| lens.moving);
        let has_lens = lens.is_some();
        let fill = rgb(if night { 0x393939 } else { 0xdedede });
        let mut bar = bar.relative();
        bar = if let Some(lens) = &lens {
            bar.child(lens.backdrop(move |bounds, w, _| {
                w.paint_quad(gpui::fill(bounds, fill).corner_radii(px(6.)));
            }))
        } else {
            bar.bg(fill)
        };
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
                .rounded(landing.resting_radius())
                .border(landing.border())
                .border_color(rgba(0))
                .when(selected && !moving, |d| {
                    d.bg(linear_gradient(
                        180.,
                        linear_color_stop(top, 0.),
                        linear_color_stop(bottom, 1.),
                    ))
                    .border_color(rgba(if night { 0xffffff26 } else { 0x00000024 }))
                    .shadow_sm()
                })
                .when(!selected, |d| {
                    d.when(!moving, |d| d.hover(|h| h.bg(rgba(0x80808018))))
                        .on_click(move |event, w, cx| {
                            // With no visible selection the flat bar has no lens.
                            if !has_lens || !lens_owns_click(event, w.is_touch_tap()) {
                                select(pointer_key.clone(), w, cx);
                            }
                        })
                });
            #[cfg(gpui_accesskit)]
            let item = item
                .role(gpui::Role::Tab)
                .aria_selected(selected)
                .aria_label(tab.title.clone());
            #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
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
            let item = item
                .relative()
                .when_some(lens.as_ref(), |d, lens| d.child(lens.target(landing)));
            #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
            let item = item.child(tabs.measure(tab.title.clone(), landing.border()));
            bar = bar.child(item.child(div().when(moving, |d| d.opacity(0.)).child(tab.title)));
        }
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let peer = tabs.publish(keys, current, self.select.clone(), lens.as_ref());
        if let Some(lens) = lens {
            bar = bar.child(lens.overlay(titles, self.select, landing));
        }
        // The page clips its own contents. Give the 23 pt bar room for
        // up to one extra height of glass, split evenly above and below.
        // The bar still clips horizontally and inherits the parent mask.
        let rim = px(12.);
        let view = div()
            .id(self.id)
            .relative()
            .size_full()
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
                    .top(-rim)
                    .py(rim)
                    .w_full()
                    .overflow_hidden()
                    .flex()
                    .justify_center()
                    .child(bar),
            );
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let view = view.child(peer);
        view.into_any_element()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_physical_mouse_clicks_belong_to_the_tab_lens() {
        let mouse = gpui::ClickEvent::Mouse(Default::default());
        let keyboard = gpui::ClickEvent::Keyboard(Default::default());
        assert!(lens_owns_click(&mouse, false));
        assert!(!lens_owns_click(&mouse, true));
        assert!(!lens_owns_click(&keyboard, false));
    }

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
