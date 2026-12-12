//! A single-level action menu with a fixed trigger and a window-bounded glass panel.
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
use std::rc::Rc;

#[derive(Clone)]
struct Item {
    label: SharedString,
    action: Option<PressAction>,
    divider: bool,
}

#[derive(Clone, Copy, Default, PartialEq, Debug)]
struct Tracking {
    open: bool,
    active: Option<usize>,
    pressed: bool,
}

impl Tracking {
    fn opened(pressed: bool) -> Self {
        Self {
            open: true,
            active: None,
            pressed,
        }
    }

    fn step(&mut self, items: &[Item], down: bool) {
        let enabled = |i: &usize| items[*i].action.is_some();
        let next = if down {
            (self.active.map_or(0, |i| i + 1)..items.len()).find(enabled)
        } else {
            (0..self.active.unwrap_or(items.len())).rev().find(enabled)
        };
        self.active = next.or(self.active);
    }
}

struct State {
    focus: FocusHandle,
    tracking: Tracking,
    scroll: ScrollHandle,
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
            scroll: ScrollHandle::new(),
            trigger_y: px(0.),
        }
    }

    fn set(&mut self, tracking: Tracking, cx: &mut Context<Self>) {
        if tracking != self.tracking {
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
        s.scroll.scroll_to_item(0);
        s.set(Tracking::opened(pressed), cx)
    });
}

/// A menu of commands. Keep its ID stable and give each item a single-line label.
/// Each enabled item owns its action. Closing the menu never invokes a fallback item.
#[derive(Clone, IntoElement)]
pub struct GlassMenu {
    id: ElementId,
    label: SharedString,
    items: Vec<Item>,
    divider: bool,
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
            items: Vec::new(),
            divider: false,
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
        if !self.disabled && !self.items.is_empty() {
            open(&state, false, w, cx);
        }
        self.popup = Some((state, position));
        self
    }

    pub fn item(
        self,
        label: impl Into<SharedString>,
        action: impl Fn(&mut Window, &mut App) + 'static,
    ) -> Self {
        self.push(label.into(), Some(Rc::new(action)))
    }
    pub fn disabled_item(self, label: impl Into<SharedString>) -> Self {
        self.push(label.into(), None)
    }
    fn push(mut self, label: SharedString, action: Option<PressAction>) -> Self {
        self.items.push(Item {
            label,
            action,
            divider: self.divider,
        });
        self.divider = false;
        self
    }
    /// Insert a divider before the next item. Leading and trailing dividers are ignored.
    pub fn separator(mut self) -> Self {
        self.divider = !self.items.is_empty();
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
        let disabled = self.disabled || self.items.is_empty();
        if disabled
            || state
                .read(cx)
                .tracking
                .active
                .is_some_and(|i| self.items.get(i).is_none_or(|e| e.action.is_none()))
        {
            dismiss(&state, cx);
        }
        let focus = state.read(cx).focus.clone();
        let tracking = state.read(cx).tracking;
        if position.is_some() && !tracking.open {
            return div().id(self.id).absolute().size_0();
        }
        let focused = !disabled && focus.is_focused(window) && window.is_window_active();
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let text = window.text_style();
        let measure = |s: &SharedString| {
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
        };
        let width = if position.is_some() {
            px(0.)
        } else {
            measure(&self.label) + px(48.)
        };
        let panel_width = (self
            .items
            .iter()
            .map(|i| measure(&i.label))
            .max()
            .unwrap_or_default()
            + px(32.))
        .max(width)
        .min((window.viewport_size().width - px(8.)).max(px(1.)));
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
                                w.prepare_glass(bounds, gpui::GlassPreparation::Surface);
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
            let scroll = state.read(cx).scroll.clone();
            let outside = state.clone();
            let release = state.clone();
            let drop_outside = state.clone();
            let top = position.map_or(state.read(cx).trigger_y, |point| point.y);
            let height = px(10.
                + self
                    .items
                    .iter()
                    .map(|item| if item.divider { 35. } else { 24. })
                    .sum::<f32>());
            let below = window.viewport_size().height
                - top
                - if position.is_some() { px(4.) } else { px(31.) };
            let above = top - px(7.);
            let flip = height > below && above > below;
            let max_height = (if flip { above } else { below }).max(px(1.));
            let panel = div()
                .id("menu-panel")
                .relative()
                .flex()
                .flex_col()
                .occlude()
                .rounded(px(13.))
                .w(panel_width)
                .max_h(max_height)
                .shadow(vec![BoxShadow {
                    color: rgba(0x00000029).into(),
                    offset: point(px(0.), px(9.)),
                    blur_radius: px(20.),
                    spread_radius: px(0.),
                    #[cfg(gpui_accesskit)]
                    inset: false,
                }])
                .child(
                    canvas(
                        |_, _, _| (),
                        move |bounds, _, w, cx| {
                            GlassSurface::at_strength(self.strength, px(13.))
                                .opaque(self.opaque)
                                .paint_lens(
                                    bounds,
                                    crate::Lens::Menu,
                                    w,
                                    crate::GlassCalibration::for_window(w, cx),
                                );
                        },
                    )
                    .absolute()
                    .inset_0()
                    .size_full(),
                )
                .on_mouse_up_out(MouseButton::Left, move |_, _, cx| {
                    // Releasing beyond the popup cancels tracking but leaves the menu open.
                    drop_outside.update(cx, |s, _| s.tracking.pressed = false);
                })
                .on_mouse_up(MouseButton::Left, move |_, _, cx| {
                    release.update(cx, |s, _| s.tracking.pressed = false);
                })
                .on_mouse_down_out(move |_, w, cx| {
                    close(&outside, w, cx);
                    w.prevent_default();
                    cx.stop_propagation();
                })
                .on_mouse_down(MouseButton::Left, |_, w, cx| {
                    w.prevent_default();
                    cx.stop_propagation();
                });
            #[cfg(target_os = "windows")]
            let menu_id = crate::windows_access::node_id(&focus, window, cx);
            #[cfg(target_os = "windows")]
            let panel = {
                use crate::windows_access::*;
                let mut node = Node::new(Role::Menu);
                node.set_label(self.label.to_string());
                node.set_modal();
                let menu_focus = tracking.active.is_none().then(|| focus.clone());
                panel.child(control(Some(menu_id), None, node, menu_focus, |_, _, _| {}))
            };
            #[cfg(gpui_accesskit)]
            let panel = panel
                .role(gpui::Role::Menu)
                .aria_label(self.label)
                .when(position.is_some(), |el| el.track_focus(&focus));
            let mut list = div()
                .id("menu-list")
                .flex()
                .flex_col()
                .p(px(5.))
                .w_full()
                .overflow_y_scroll()
                .track_scroll(&scroll);
            let accent = self.accent.unwrap_or_else(|| rgba(0x007affff).into());
            for (i, item) in self.items.iter().enumerate() {
                let selected = tracking.active == Some(i);
                let enabled = item.action.is_some();
                let on_move = state.clone();
                let on_leave = state.clone();
                let on_down = state.clone();
                let on_up = state.clone();
                let action = item.action.clone().map(|action| {
                    let state = state.clone();
                    Rc::new(move |w: &mut Window, cx: &mut App| activate(&state, &action, w, cx))
                        as PressAction
                });
                let choose = action.clone();
                let color = if selected {
                    rgba(0xffffffff)
                } else if enabled {
                    foreground
                } else {
                    rgba(if dark { 0xffffff66 } else { 0x0000004d })
                };
                let mut row = div()
                    .id(("command", i))
                    .relative()
                    .w_full()
                    .h(px(24.))
                    .flex_none()
                    .rounded(px(7.))
                    .pl(px(11.))
                    .pr(px(8.))
                    .text_size(px(13.))
                    .line_height(px(24.))
                    .text_color(color)
                    .when(selected, |el| {
                        el.bg(accent).child(
                            canvas(
                                |_, _, _| (),
                                move |bounds, _, w, _| {
                                    w.on_mouse_event(
                                        move |event: &gpui::MouseMoveEvent, phase, _, cx| {
                                            if phase.capture() && !bounds.contains(&event.position)
                                            {
                                                on_leave.update(cx, |s, cx| {
                                                    if s.tracking.active == Some(i) {
                                                        s.set(
                                                            Tracking {
                                                                active: None,
                                                                ..s.tracking
                                                            },
                                                            cx,
                                                        );
                                                    }
                                                });
                                            }
                                        },
                                    );
                                },
                            )
                            .absolute()
                            .inset_0()
                            .size_full(),
                        )
                    })
                    .child(div().truncate().child(item.label.clone()))
                    .on_mouse_move(move |_, _, cx| {
                        on_move.update(cx, |s, cx| {
                            s.set(
                                Tracking {
                                    active: enabled.then_some(i),
                                    ..s.tracking
                                },
                                cx,
                            )
                        })
                    })
                    .on_mouse_down(MouseButton::Left, move |_, w, cx| {
                        w.prevent_default();
                        cx.stop_propagation();
                        on_down.update(cx, |s, cx| {
                            s.set(
                                Tracking {
                                    active: enabled.then_some(i),
                                    pressed: true,
                                    ..s.tracking
                                },
                                cx,
                            )
                        });
                    })
                    .on_mouse_up(MouseButton::Left, move |_, w, cx| {
                        let pressed = on_up.read(cx).tracking.pressed;
                        on_up.update(cx, |s, _| s.tracking.pressed = false);
                        if pressed && let Some(action) = &choose {
                            action(w, cx);
                        }
                        cx.stop_propagation();
                    });
                #[cfg(target_os = "windows")]
                {
                    use crate::windows_access::*;
                    let mut node = Node::new(Role::MenuItem);
                    node.set_label(item.label.to_string());
                    if enabled {
                        node.add_action(Action::Focus);
                        node.add_action(Action::Click);
                    } else {
                        node.set_disabled();
                    }
                    let accessible_action = action.clone();
                    let menu = state.clone();
                    row = row.child(control(
                        None,
                        Some(menu_id),
                        node,
                        selected.then(|| focus.clone()),
                        move |request, w, cx| match request.action {
                            Action::Focus if enabled && menu.read(cx).tracking.open => {
                                crate::focus::focus(&menu.read(cx).focus.clone(), w, cx);
                                menu.update(cx, |s, cx| {
                                    s.scroll.scroll_to_item(i);
                                    s.set(
                                        Tracking {
                                            active: Some(i),
                                            ..s.tracking
                                        },
                                        cx,
                                    );
                                });
                            }
                            Action::Click => {
                                if let Some(choose) = &accessible_action {
                                    choose(w, cx);
                                }
                            }
                            _ => {}
                        },
                    ));
                }
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                {
                    row = row.child(peer(
                        item.label.clone(),
                        focus.clone(),
                        action,
                        true,
                        false,
                        selected,
                    ));
                }
                #[cfg(gpui_accesskit)]
                {
                    row = row
                        .role(gpui::Role::MenuItem)
                        .aria_label(item.label.clone())
                        .aria_disabled(!enabled)
                        .aria_selected(selected)
                        .when_some(action, |el, action| {
                            el.on_a11y_action(gpui::AccessibleAction::Click, move |_, w, cx| {
                                action(w, cx)
                            })
                        });
                }
                list = list.child(
                    div()
                        .w_full()
                        .flex_none()
                        .when(item.divider, |el| {
                            el.child(div().mx(px(11.)).my(px(5.)).h(px(1.)).bg(rgba(if dark {
                                0xffffff28
                            } else {
                                0x00000023
                            })))
                        })
                        .child(row),
                );
            }
            let popup = anchored()
                .anchor(if flip {
                    Anchor::BottomLeft
                } else {
                    Anchor::TopLeft
                })
                .snap_to_window_with_margin(px(4.));
            let popup = match position {
                Some(point) => popup.position(point),
                None => popup.offset(point(px(-5.), if flip { px(-3.) } else { px(27.) })),
            }
            .child(panel.child(list));
            trigger = trigger.child(
                div()
                    .absolute()
                    .top_0()
                    .left_0()
                    .child(deferred(popup).with_priority(2)),
            );
        }
        let down = state.clone();
        let up = state.clone();
        let items = self.items;
        trigger
            .when(!cfg!(gpui_accesskit) || position.is_none(), |el| {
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
                if event.keystroke.modifiers != Default::default() {
                    return;
                }
                let key = event.keystroke.key.as_str();
                let mut next = state.read(cx).tracking;
                match key {
                    "space" | "enter" if !event.is_held => {
                        if next.open
                            && let Some(i) = next.active
                        {
                            if let Some(action) =
                                items.get(i).and_then(|entry| entry.action.as_ref())
                            {
                                activate(&state, action, w, cx);
                            }
                        } else if position.is_none() {
                            toggle(w, cx);
                        }
                    }
                    "escape" if next.open => close(&state, w, cx),
                    "up" | "down" => {
                        next.open = true;
                        next.step(&items, key == "down");
                        state.update(cx, |s, cx| {
                            if let Some(i) = next.active {
                                s.scroll.scroll_to_item(i);
                            }
                            s.set(next, cx);
                        });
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
        assert_eq!(menu.items.len(), 3);
        assert!(!menu.items[0].divider);
        assert!(menu.items[2].divider);
        for (down, first, last) in [(true, 0, 2), (false, 2, 0)] {
            let mut t = Tracking::opened(false);
            for (direction, expected) in [(down, first), (down, last), (down, last), (!down, first)]
            {
                t.step(&menu.items, direction);
                assert_eq!(t.active, Some(expected));
            }
        }
    }

    #[test]
    fn no_action_means_no_keyboard_target() {
        let menu = GlassMenu::new("layers", "Layers").disabled_item("Unavailable");
        for rows in [&[][..], &menu.items[..]] {
            let mut t = Tracking::opened(false);
            t.step(rows, true);
            t.step(rows, false);
            assert_eq!(t, Tracking::opened(false));
        }
    }
}
