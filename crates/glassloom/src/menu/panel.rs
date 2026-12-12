//! Sibling overlays keep child panels out of the parent's scroll clip.
use super::{model::Item, *};
use gpui::{Bounds, Pixels, Point};

pub(super) struct Panels {
    pub state: Entity<State>,
    pub width: Pixels,
    pub position: Option<Point<Pixels>>,
    pub dark: bool,
    pub opaque: bool,
    pub strength: f32,
    pub accent: Hsla,
}

#[cfg(any(target_os = "windows", gpui_accesskit))]
fn submenu_description(expanded: bool) -> &'static str {
    if expanded {
        "Submenu, expanded"
    } else {
        "Submenu, collapsed"
    }
}

fn child_position(
    parent: Bounds<Pixels>,
    top: Pixels,
    width: Pixels,
    viewport: Pixels,
    prefer_left: bool,
) -> (Point<Pixels>, bool) {
    let right = viewport - parent.right() - px(4.);
    let left = parent.left() - px(4.);
    let use_left = if left >= width && right >= width {
        prefer_left
    } else {
        right < width && left > right
    };
    let x = if use_left {
        parent.left() - width
    } else {
        parent.right()
    };
    (point(x, top - px(5.)), use_left)
}

impl Panels {
    pub(super) fn render(
        self,
        mut label: SharedString,
        mut items: &[Item],
        tracking: &Tracking,
        window: &mut Window,
        cx: &mut App,
    ) -> Vec<gpui::Div> {
        let mut panels = Vec::with_capacity(tracking.path.len() + 1);
        let state = &self.state;
        let (dark, opaque, strength, accent) = (self.dark, self.opaque, self.strength, self.accent);
        let foreground = rgba(if dark { 0xffffffff } else { 0x000000ff });
        let viewport = window.viewport_size();
        let mut left = false;
        #[cfg(any(target_os = "windows", target_os = "macos", gpui_accesskit))]
        let focus = state.read(cx).focus.clone();
        for depth in 0..=tracking.path.len() {
            let scroll = state.read(cx).scrolls[depth].clone();
            let panel_width = items
                .iter()
                .map(|i| {
                    measure(window, &i.label)
                        + if i.children().is_some() {
                            px(48.)
                        } else {
                            px(32.)
                        }
                })
                .max()
                .unwrap_or_default()
                .max(if depth == 0 { self.width } else { px(0.) })
                .min((viewport.width - px(8.)).max(px(1.)));
            let position = if depth == 0 {
                self.position
            } else {
                let parent = &state.read(cx).scrolls[depth - 1];
                let Some(row) = parent.bounds_for_item(tracking.path[depth - 1]) else {
                    // Consecutive key events can arrive before the parent has laid out.
                    window.request_animation_frame();
                    break;
                };
                let top = row.bottom() + parent.offset().y - px(24.);
                let (origin, opens_left) =
                    child_position(parent.bounds(), top, panel_width, viewport.width, left);
                left = opens_left;
                Some(origin)
            };
            // Child overlays use the last completed layout. When scrolling or
            // resizing moves the anchor during prepaint, refresh it once.
            let anchor = tracking.path.get(depth).map(|&i| {
                (
                    scroll.clone(),
                    i,
                    scroll.bounds(),
                    scroll.offset(),
                    scroll.bounds_for_item(i),
                )
            });
            let outside = state.clone();
            let release = state.clone();
            let drop_outside = state.clone();
            let top = position.map_or(state.read(cx).trigger_y, |point| point.y);
            let height = px(10.
                + items
                    .iter()
                    .map(|item| if item.divider { 35. } else { 24. })
                    .sum::<f32>());
            let below = window.viewport_size().height
                - top
                - if position.is_some() { px(4.) } else { px(31.) };
            let above = top - px(7.);
            let flip = depth == 0 && height > below && above > below;
            let max_height = (if depth > 0 {
                viewport.height - px(8.)
            } else if flip {
                above
            } else {
                below
            })
            .max(px(1.));
            let panel = div()
                .id(("menu-panel", depth))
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
                            if let Some((list, i, bounds, offset, row)) = anchor
                                && (list.bounds() != bounds
                                    || list.offset() != offset
                                    || list.bounds_for_item(i) != row)
                            {
                                w.refresh();
                            }
                            GlassSurface::at_strength(strength, px(13.))
                                .opaque(opaque)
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
                .when(depth == 0, |el| {
                    el.on_mouse_up_out(MouseButton::Left, move |event, _, cx| {
                        // All panels participate in a single drag, even when a
                        // child opens outside the root's hitbox.
                        if !drop_outside.read(cx).inside(&event.position) {
                            drop_outside.update(cx, |s, _| s.tracking.pressed = false);
                        }
                    })
                })
                .on_mouse_up(MouseButton::Left, move |_, _, cx| {
                    release.update(cx, |s, _| s.tracking.pressed = false);
                })
                .when(depth == 0, |el| {
                    el.on_mouse_down_out(move |event, w, cx| {
                        if !outside.read(cx).inside(&event.position) {
                            close(&outside, w, cx);
                            w.prevent_default();
                            cx.stop_propagation();
                        }
                    })
                })
                .on_mouse_down(MouseButton::Left, |_, w, cx| {
                    w.prevent_default();
                    cx.stop_propagation();
                });
            #[cfg(target_os = "windows")]
            let menu_id = state.update(cx, |s, _| {
                let ids = &mut s.menu_ids[depth];
                ids.rows
                    .resize_with(items.len(), crate::windows_access::fresh_id);
                ids.panel
            });
            #[cfg(target_os = "windows")]
            let panel = {
                use crate::windows_access::*;
                let mut node = Node::new(Role::Menu);
                node.set_label(label.to_string());
                // Windows filters the tree to the last modal root. Keep
                // expanded panels under their own opening command.
                let parent = if depth == 0 {
                    node.set_modal();
                    None
                } else {
                    Some(state.read(cx).menu_ids[depth - 1].rows[tracking.path[depth - 1]])
                };
                let menu_focus = (depth == tracking.path.len() && tracking.active.is_none())
                    .then(|| focus.clone());
                panel.child(control(
                    Some(menu_id),
                    parent,
                    node,
                    menu_focus,
                    |_, _, _| {},
                ))
            };
            #[cfg(gpui_accesskit)]
            let panel = panel
                .role(gpui::Role::Menu)
                .aria_label(label.clone())
                // A deferred panel is a sibling in the accessibility tree.
                // Associate our one focus handle with the deepest panel so its
                // highlighted command can report active descendant focus.
                .when(depth == tracking.path.len(), |el| {
                    el.track_focus(&focus).tab_stop(false)
                });
            let mut list = div()
                .id("menu-list")
                .flex()
                .flex_col()
                .p(px(5.))
                .w_full()
                .overflow_y_scroll()
                .track_scroll(&scroll);
            let path: Rc<[usize]> = Rc::from(&tracking.path[..depth]);
            for (i, item) in items.iter().enumerate() {
                let selected = tracking.selected(depth) == Some(i);
                let enabled = item.enabled();
                let branch = item.children().is_some();
                let expanded = tracking.path.get(depth) == Some(&i);
                let on_move = state.clone();
                let on_leave = state.clone();
                let on_down = state.clone();
                let on_up = state.clone();
                let action = match &item.command {
                    Command::Invoke(callback) => {
                        let callback = callback.clone();
                        let state = state.clone();
                        let path = path.clone();
                        Some(Rc::new(move |w: &mut Window, cx: &mut App| {
                            if state.read(cx).tracking.path.starts_with(&path) {
                                activate(&state, &callback, w, cx)
                            }
                        }) as PressAction)
                    }
                    Command::Branch(children) => {
                        let first = children.items.iter().position(Item::enabled);
                        let state = state.clone();
                        let path = path.clone();
                        Some(Rc::new(move |_: &mut Window, cx: &mut App| {
                            state.update(cx, |s, cx| {
                                if s.tracking.open && s.tracking.path.starts_with(&path) {
                                    let mut next = s.tracking.clone();
                                    next.path.truncate(depth);
                                    next.path.push(i);
                                    next.active = first;
                                    s.navigate(next, cx);
                                }
                            });
                        }) as PressAction)
                    }
                    Command::Disabled => None,
                };
                let choose = if branch { None } else { action.clone() };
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
                    .pr(if branch { px(24.) } else { px(8.) })
                    .text_size(px(13.))
                    .line_height(px(24.))
                    .text_color(color)
                    .when(selected, |el| {
                        el.bg(accent).when(!expanded, |el| {
                            el.child(
                                canvas(
                                    |_, _, _| (),
                                    move |bounds, _, w, _| {
                                        w.on_mouse_event(
                                            move |event: &gpui::MouseMoveEvent, phase, _, cx| {
                                                if phase.capture()
                                                    && !bounds.contains(&event.position)
                                                {
                                                    on_leave.update(cx, |s, cx| {
                                                        if s.tracking.path.len() == depth
                                                            && s.tracking.active == Some(i)
                                                        {
                                                            s.set(
                                                                Tracking {
                                                                    active: None,
                                                                    ..s.tracking.clone()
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
                    })
                    .when(branch, |el| {
                        el.child(
                            canvas(
                                |_, _, _| (),
                                move |bounds, _, w, _| {
                                    let c = bounds.center();
                                    let mut arrow = PathBuilder::stroke(px(1.5));
                                    arrow.move_to(c + point(px(-1.7), px(-3.5)));
                                    arrow.line_to(c + point(px(1.7), px(0.)));
                                    arrow.line_to(c + point(px(-1.7), px(3.5)));
                                    if let Ok(path) = arrow.build() {
                                        w.paint_path(path, color);
                                    }
                                },
                            )
                            .absolute()
                            .right(px(8.))
                            .top_0()
                            .w(px(9.))
                            .h_full(),
                        )
                    })
                    .child(div().truncate().child(item.label.clone()))
                    .on_mouse_move(move |event, w, cx| {
                        on_move.update(cx, |s, cx| {
                            let mut next = s.tracking.clone();
                            next.point(depth, enabled.then_some(i), branch);
                            s.hover(depth, next, event.position, w, cx)
                        })
                    })
                    .on_mouse_down(MouseButton::Left, move |event, w, cx| {
                        w.prevent_default();
                        cx.stop_propagation();
                        on_down.update(cx, |s, cx| {
                            let mut next = s.tracking.clone();
                            next.point(depth, enabled.then_some(i), branch);
                            next.pressed = true;
                            s.set(next, cx);
                            if branch {
                                s.aim = Some(aim::Aim::new(depth, event.position));
                            }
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
                    if branch {
                        node.set_has_popup(gpui::windows_accesskit::HasPopup::Menu);
                        // AccessKit 0.21 suppresses Invoke on expandable nodes.
                        // The pinned UIA provider lacks ExpandCollapse, so use
                        // FullDescription to expose the state and retain Invoke.
                        node.set_description(submenu_description(expanded));
                    }
                    if enabled {
                        node.add_action(Action::Focus);
                        node.add_action(Action::Click);
                    } else {
                        node.set_disabled();
                    }
                    let accessible_action = action.clone();
                    let menu = state.clone();
                    row = row.child(control(
                        Some(state.read(cx).menu_ids[depth].rows[i]),
                        Some(menu_id),
                        node,
                        (selected && !expanded).then(|| focus.clone()),
                        move |request, w, cx| match request.action {
                            Action::Focus if enabled && menu.read(cx).tracking.open => {
                                crate::focus::focus(&menu.read(cx).focus.clone(), w, cx);
                                menu.update(cx, |s, cx| {
                                    let mut next = s.tracking.clone();
                                    next.point(depth, Some(i), false);
                                    s.navigate(next, cx);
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
                        expanded,
                        selected && !expanded,
                    ));
                }
                #[cfg(gpui_accesskit)]
                {
                    row = row
                        .role(gpui::Role::MenuItem)
                        .aria_label(item.label.clone())
                        .aria_disabled(!enabled)
                        .aria_selected(selected)
                        .when(selected && !expanded, |el| el.aria_active_descendant())
                        .when(branch, |el| {
                            // The pinned AT-SPI adapter omits AccessKit's expanded bit.
                            el.aria_expanded(expanded)
                                .aria_description(submenu_description(expanded))
                        })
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
            panels.push(
                div()
                    .absolute()
                    .top_0()
                    .left_0()
                    .child(deferred(popup).with_priority(2 + depth)),
            );
            if let Some(&index) = tracking.path.get(depth) {
                let owner = &items[index];
                label = owner.label.clone();
                items = owner.children().expect("validated branch");
            }
        }
        panels
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use gpui::size;

    #[test]
    fn panels_flip_at_a_window_edge_and_keep_the_open_direction() {
        let p = |x| Bounds::new(point(px(x), px(78.)), size(px(90.), px(140.)));
        let origin = |x, left| child_position(p(x), px(123.), px(95.), px(640.), left);
        assert_eq!(origin(120., false), (point(px(210.), px(118.)), false));
        assert_eq!(origin(540., false), (point(px(445.), px(118.)), true));
        assert_eq!(origin(350., true), (point(px(255.), px(118.)), true));
        assert_eq!(origin(4., true), (point(px(94.), px(118.)), false));
    }
}
