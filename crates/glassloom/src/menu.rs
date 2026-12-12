//! Cascading command menus with one focus owner and window-bounded glass panels.
mod aim;
mod model;
mod panel;
use crate::{GlassSurface, button::PressAction};
#[cfg(gpui_accesskit)]
use gpui::Anchor;
#[cfg(not(gpui_accesskit))]
use gpui::Corner as Anchor;
use gpui::{
    App, BoxShadow, Context, ElementId, Entity, FocusHandle, Hsla, KeyDownEvent, MouseButton,
    PathBuilder, ScrollHandle, SharedString, Window, WindowAppearance, anchored, canvas, deferred,
    div, point, prelude::*, px, rgba,
};
pub use model::GlassMenuItems;
use model::{Command, Tracking};
use std::rc::Rc;

#[cfg(target_os = "windows")]
struct MenuIds {
    panel: crate::windows_access::NodeId,
    rows: Vec<crate::windows_access::NodeId>,
}

#[cfg(target_os = "windows")]
impl MenuIds {
    fn new() -> Self {
        Self {
            panel: crate::windows_access::fresh_id(),
            rows: Vec::new(),
        }
    }
}

struct State {
    focus: FocusHandle,
    tracking: Tracking,
    typeahead: model::Typeahead,
    aim: Option<aim::Aim>,
    scrolls: Vec<ScrollHandle>,
    #[cfg(target_os = "windows")]
    menu_ids: Vec<MenuIds>,
    trigger_y: gpui::Pixels,
    return_focus: Option<FocusHandle>,
}

impl State {
    fn new(
        focus: FocusHandle,
        return_focus: Option<FocusHandle>,
        w: &mut Window,
        cx: &mut Context<Self>,
    ) -> Self {
        cx.on_blur(&focus, w, |s: &mut Self, _, cx| {
            s.set(Tracking::default(), cx)
        })
        .detach();
        cx.observe_window_activation(w, |s: &mut Self, w, cx| {
            if !w.is_window_active() {
                s.set(Tracking::default(), cx);
            }
        })
        .detach();
        Self {
            focus,
            return_focus,
            tracking: Tracking::default(),
            typeahead: Default::default(),
            aim: None,
            scrolls: vec![ScrollHandle::new()],
            #[cfg(target_os = "windows")]
            menu_ids: vec![MenuIds::new()],
            trigger_y: px(0.),
        }
    }

    fn inside(&self, position: &gpui::Point<gpui::Pixels>) -> bool {
        self.scrolls
            .iter()
            .any(|list| list.bounds().contains(position))
    }

    fn navigate(&mut self, next: Tracking, cx: &mut Context<Self>) {
        self.set(next, cx);
        if let Some(index) = self.tracking.active {
            self.scrolls[self.tracking.path.len()].scroll_to_item(index);
        }
    }

    fn set(&mut self, tracking: Tracking, cx: &mut Context<Self>) {
        self.aim = None;
        self.typeahead = Default::default();
        if tracking != self.tracking {
            // Preserve the scroll offsets of common ancestors. Siblings at
            // the same depth are independent lists and start at the top.
            if tracking.path != self.tracking.path {
                let common = tracking
                    .path
                    .iter()
                    .zip(&self.tracking.path)
                    .take_while(|(a, b)| a == b)
                    .count();
                self.scrolls.truncate(common + 1);
                self.scrolls
                    .resize_with(tracking.path.len() + 1, ScrollHandle::new);
                #[cfg(target_os = "windows")]
                {
                    self.menu_ids.truncate(common + 1);
                    self.menu_ids
                        .resize_with(tracking.path.len() + 1, MenuIds::new);
                }
            }
            self.tracking = tracking;
            cx.notify();
        }
    }
}

fn dismiss(state: &Entity<State>, cx: &mut App) {
    state.update(cx, |s, cx| s.set(Tracking::default(), cx));
}

fn close(state: &Entity<State>, w: &mut Window, cx: &mut App) {
    let s = state.read(cx);
    let restore = s
        .return_focus
        .clone()
        .filter(|target| s.focus.is_focused(w) && target.is_rendered(w));
    dismiss(state, cx);
    if let Some(handle) = restore {
        crate::focus::focus(&handle, w, cx);
    }
}

fn activate(state: &Entity<State>, action: &PressAction, w: &mut Window, cx: &mut App) {
    if state.read(cx).tracking.open {
        close(state, w, cx);
        action(w, cx);
    }
}

fn open(state: &Entity<State>, pressed: bool, w: &mut Window, cx: &mut App) {
    let focus = state.read(cx).focus.clone();
    #[cfg(gpui_accesskit)]
    w.focus(&focus, cx);
    #[cfg(not(gpui_accesskit))]
    w.focus(&focus);
    state.update(cx, |s, cx| {
        s.scrolls[0].scroll_to_item(0);
        s.set(Tracking::opened(pressed), cx)
    });
}

/// A menu of commands. Keep its ID stable and give each item a single-line label.
/// Each enabled item owns its action. Closing the menu never invokes a fallback item.
#[derive(Clone, IntoElement)]
pub struct GlassMenu {
    id: ElementId,
    label: SharedString,
    commands: GlassMenuItems,
    focus: Option<FocusHandle>,
    disabled: bool,
    opaque: bool,
    strength: f32,
    accent: Option<Hsla>,
    popup: Option<(Entity<State>, gpui::Point<gpui::Pixels>)>,
}

impl GlassMenu {
    pub fn new(id: impl Into<ElementId>, label: impl Into<SharedString>) -> Self {
        Self {
            id: id.into(),
            label: label.into(),
            commands: GlassMenuItems::default(),
            focus: None,
            disabled: false,
            opaque: false,
            strength: 0.5,
            accent: None,
            popup: None,
        }
    }
    /// Present commands at a window-relative point. Keep the returned menu in the view
    /// and render it as an overlay. Escape or activation restores the previous focus.
    pub fn open_at(
        mut self,
        position: gpui::Point<gpui::Pixels>,
        w: &mut Window,
        cx: &mut App,
    ) -> Self {
        let restore = w.focused(cx);
        let state = cx.new(|cx| State::new(cx.focus_handle(), restore, w, cx));
        w.observe(&state, cx, |_, w, _| w.refresh()).detach();
        if !self.disabled && !self.commands.items.is_empty() {
            open(&state, false, w, cx);
        }
        self.popup = Some((state, position));
        self
    }

    pub fn item(
        mut self,
        label: impl Into<SharedString>,
        action: impl Fn(&mut Window, &mut App) + 'static,
    ) -> Self {
        self.commands = self.commands.item(label, action);
        self
    }

    pub fn disabled_item(mut self, label: impl Into<SharedString>) -> Self {
        self.commands = self.commands.disabled_item(label);
        self
    }

    /// Add a nested panel. Hover, Right or an accessibility click opens it.
    /// The parent stays highlighted until the user returns or chooses a sibling.
    pub fn submenu(
        mut self,
        label: impl Into<SharedString>,
        build: impl FnOnce(GlassMenuItems) -> GlassMenuItems,
    ) -> Self {
        self.commands = self.commands.submenu(label, build);
        self
    }

    /// Insert a divider before the next item. Leading and trailing dividers are ignored.
    pub fn separator(mut self) -> Self {
        self.commands = self.commands.separator();
        self
    }
    pub fn track_focus(mut self, focus: &FocusHandle) -> Self {
        self.focus = Some(focus.clone());
        self
    }
    pub fn disabled(mut self, value: bool) -> Self {
        self.disabled = value;
        self
    }
    pub fn opaque(mut self, value: bool) -> Self {
        self.opaque = value;
        self
    }
    pub fn strength(mut self, value: f32) -> Self {
        self.strength = value;
        self
    }
    pub fn accent(mut self, value: impl Into<Hsla>) -> Self {
        self.accent = Some(value.into());
        self
    }
}

#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
fn peer(
    label: SharedString,
    focus: FocusHandle,
    action: Option<PressAction>,
    item: bool,
    expanded: bool,
    focused: bool,
) -> impl IntoElement {
    canvas(
        |_, _, _| (),
        move |bounds, _, w, cx| {
            let enabled = action.is_some();
            let action = action.unwrap_or_else(|| Rc::new(|_, _| {}));
            let node = w.use_keyed_state("menu-access", cx, |w, cx| {
                crate::button_access::Peer::new(w, cx, focus.clone(), action.clone())
            });
            node.update(cx, |node, _| {
                if let Some(node) = node {
                    node.menu_role(item, expanded);
                    node.update(
                        &label,
                        bounds.intersect(&w.content_mask().bounds),
                        enabled,
                        focused,
                        None,
                        action,
                    )
                }
            });
        },
    )
    .absolute()
    .inset_0()
    .size_full()
}

fn measure(window: &Window, s: &SharedString) -> gpui::Pixels {
    let text = window.text_style();
    let line = s.lines().next().unwrap_or_default();
    window
        .text_system()
        .shape_line(
            line.to_owned().into(),
            px(13.),
            &[text.to_run(line.len())],
            None,
        )
        .width
        .ceil()
}

impl RenderOnce for GlassMenu {
    fn render(mut self, window: &mut Window, cx: &mut App) -> impl IntoElement {
        self.opaque |= crate::reduced_transparency(window);
        let (state, position) = match self.popup {
            Some((ref state, point)) => (state.clone(), Some(point)),
            None => (
                window.use_keyed_state(self.id.clone(), cx, |w, cx| {
                    let focus = self.focus.unwrap_or_else(|| cx.focus_handle());
                    State::new(focus, None, w, cx)
                }),
                None,
            ),
        };
        let disabled = self.disabled || self.commands.items.is_empty();
        let items = self.commands.items;
        if disabled || !state.read(cx).tracking.valid(&items) {
            dismiss(&state, cx);
        }
        let focus = state.read(cx).focus.clone();
        let tracking = state.read(cx).tracking.clone();
        if position.is_some() && !tracking.open {
            return div().id(self.id).absolute().size_0();
        }
        let focused = !disabled && focus.is_focused(window) && window.is_window_active();
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let width = if position.is_some() {
            px(0.)
        } else {
            measure(window, &self.label) + px(48.)
        };
        let foreground = rgba(if dark { 0xffffffff } else { 0x000000ff });
        let tint = if self.opaque {
            if dark { 0x464648ff } else { 0xe1e1e4ff }
        } else {
            match (dark, tracking.open) {
                (true, true) => 0xffffff33,
                (true, false) => 0xffffff1a,
                (false, true) => 0x0000002b,
                (false, false) => 0x00000016,
            }
        };
        let geometry = state.clone();
        let mut trigger = if position.is_some() {
            div().id(self.id).absolute().top_0().left_0().size_0()
        } else {
            div()
                .id(self.id)
                .relative()
                .flex_none()
                .w(width)
                .h(px(24.))
                .rounded(px(6.))
                .bg(rgba(tint))
                .text_size(px(13.))
                .line_height(px(24.))
                .text_color(foreground)
                .when(disabled, |el| el.opacity(0.45))
                .child(div().pl(px(12.)).child(self.label.clone()))
                .child(
                    canvas(
                        |_, _, _| (),
                        move |bounds, _, w, cx| {
                            #[cfg(all(target_os = "linux", gpui_accesskit))]
                            if !disabled && !self.opaque && !tracking.open {
                                w.prepare_glass(bounds, gpui::GlassPreparation::SURFACE);
                            }
                            if geometry.read(cx).trigger_y != bounds.top() {
                                geometry.update(cx, |s, cx| {
                                    s.trigger_y = bounds.top();
                                    if s.tracking.open {
                                        cx.notify();
                                    }
                                });
                            }
                            let c = bounds.center();
                            let mut path = PathBuilder::stroke(px(1.6));
                            path.move_to(c + point(px(-3.4), px(-1.6)));
                            path.line_to(c + point(px(0.), px(1.6)));
                            path.line_to(c + point(px(3.4), px(-1.6)));
                            if let Ok(path) = path.build() {
                                w.paint_path(path, foreground);
                            }
                        },
                    )
                    .absolute()
                    .right(px(8.))
                    .top_0()
                    .w(px(10.))
                    .h_full(),
                )
                .when(focused, |el| {
                    el.child(
                        div()
                            .absolute()
                            .inset(px(-3.))
                            .border(px(3.))
                            .border_color(rgba(0x2484ff82))
                            .rounded(px(9.)),
                    )
                })
        };
        let opener = state.clone();
        let toggle: PressAction = Rc::new(move |w, cx| {
            if opener.read(cx).tracking.open {
                dismiss(&opener, cx)
            } else {
                open(&opener, false, w, cx)
            }
        });
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        {
            if position.is_none() {
                trigger = trigger.child(peer(
                    self.label.clone(),
                    focus.clone(),
                    (!disabled).then(|| toggle.clone()),
                    false,
                    tracking.open,
                    focused,
                ));
            }
        }
        #[cfg(gpui_accesskit)]
        {
            let action = toggle.clone();
            if position.is_none() {
                trigger = trigger
                    .role(gpui::Role::Button)
                    .aria_label(self.label.clone())
                    .aria_expanded(tracking.open)
                    .aria_disabled(disabled)
                    .when(!disabled, |el| {
                        el.on_a11y_action(gpui::AccessibleAction::Click, move |_, w, cx| {
                            action(w, cx)
                        })
                    });
            }
        }
        #[cfg(target_os = "windows")]
        if position.is_none() {
            use crate::windows_access::*;
            let mut node = Node::new(Role::Button);
            node.set_label(self.label.to_string());
            // The pinned UIA adapter has Invoke for popup buttons, but no
            // ExpandCollapse provider. The open popup exposes its own Menu tree.
            node.set_has_popup(gpui::windows_accesskit::HasPopup::Menu);
            if disabled {
                node.set_disabled()
            } else {
                node.add_action(Action::Click);
                node.add_action(Action::Focus);
            }
            let handle = focus.clone();
            let toggle = toggle.clone();
            trigger = trigger.child(control(
                None,
                None,
                node,
                Some(handle.clone()),
                move |req, w, cx| match req.action {
                    Action::Focus => crate::focus::focus(&handle, w, cx),
                    Action::Click => toggle(w, cx),
                    _ => {}
                },
            ));
        }
        if disabled {
            return trigger;
        }
        if tracking.open {
            let panels = panel::Panels {
                state: state.clone(),
                width,
                position,
                dark,
                strength: self.strength,
                opaque: self.opaque,
                accent: self.accent.unwrap_or_else(|| rgba(0x007affff).into()),
            };
            trigger = trigger.children(panels.render(self.label, &items, &tracking, window, cx));
        }
        let down = state.clone();
        let up = state.clone();
        trigger
            .when(!cfg!(gpui_accesskit) || !tracking.open, |el| {
                el.track_focus(&focus)
            })
            .tab_stop(position.is_none())
            .when(position.is_none(), |el| {
                el.on_mouse_down(MouseButton::Left, move |_, w, cx| {
                    open(&down, true, w, cx);
                    w.prevent_default();
                    cx.stop_propagation();
                })
                .on_mouse_up(MouseButton::Left, move |_, _, cx| {
                    up.update(cx, |s, _| s.tracking.pressed = false)
                })
            })
            .on_key_down(move |event: &KeyDownEvent, w, cx| {
                let key = event.keystroke.key.as_str();
                let mut modifiers = event.keystroke.modifiers;
                let shift = modifiers.shift;
                modifiers.shift = false;
                if modifiers != Default::default() {
                    return;
                }
                let mut next = state.read(cx).tracking.clone();
                let Some(current) = next.current(&items) else {
                    return;
                };
                let typed = event.keystroke.key_char.as_deref().unwrap_or(key);
                if next.open
                    && typed.chars().count() == 1
                    && typed.chars().all(|c| !c.is_control() && !c.is_whitespace())
                {
                    state.update(cx, |s, cx| {
                        s.aim = None;
                        if let Some(i) =
                            s.typeahead
                                .find(current, next.active, typed, std::time::Instant::now())
                        {
                            s.tracking.active = Some(i);
                            s.scrolls[next.path.len()].scroll_to_item(i);
                            cx.notify();
                        }
                    });
                    cx.stop_propagation();
                    return;
                }
                if shift {
                    return;
                }
                match key {
                    "space" | "enter" if !event.is_held => {
                        if next.open
                            && let Some(i) = next.active
                        {
                            if next.enter(current) {
                                state.update(cx, |s, cx| s.navigate(next, cx));
                            } else if let Some(Command::Invoke(action)) =
                                current.get(i).map(|e| &e.command)
                            {
                                activate(&state, action, w, cx);
                            }
                        } else if next.path.is_empty() && position.is_none() {
                            toggle(w, cx);
                        }
                    }
                    "right" if next.open => {
                        if next.enter(current) {
                            state.update(cx, |s, cx| s.navigate(next, cx));
                        }
                    }
                    "left" | "escape" if next.open => {
                        if next.back() {
                            state.update(cx, |s, cx| s.navigate(next, cx));
                        } else if key == "escape" {
                            close(&state, w, cx);
                        } else {
                            return;
                        }
                    }
                    "home" | "end" if next.open => {
                        next.active = None;
                        next.step(current, key == "home");
                        state.update(cx, |s, cx| s.navigate(next, cx));
                    }
                    "up" | "down" => {
                        next.open = true;
                        next.step(current, key == "down");
                        state.update(cx, |s, cx| s.navigate(next, cx));
                    }
                    _ => return,
                }
                cx.stop_propagation();
            })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn navigation_skips_disabled_rows_and_stops_at_ends() {
        let menu = GlassMenu::new("layers", "Layers")
            .separator()
            .item("Depth", |_, _| {})
            .disabled_item("Currents")
            .separator()
            .separator()
            .item("Reset", |_, _| {})
            .separator();
        assert_eq!(menu.commands.items.len(), 3);
        assert!(!menu.commands.items[0].divider);
        assert!(menu.commands.items[2].divider);
        for (down, first, last) in [(true, 0, 2), (false, 2, 0)] {
            let mut t = Tracking::opened(false);
            for (direction, expected) in [(down, first), (down, last), (down, last), (!down, first)]
            {
                t.step(&menu.commands.items, direction);
                assert_eq!(t.active, Some(expected));
            }
        }
    }

    #[test]
    fn no_action_means_no_keyboard_target() {
        let menu = GlassMenu::new("layers", "Layers").disabled_item("Unavailable");
        for rows in [&[][..], &menu.commands.items[..]] {
            let mut t = Tracking::opened(false);
            t.step(rows, true);
            t.step(rows, false);
            assert_eq!(t, Tracking::opened(false));
        }
    }
}
