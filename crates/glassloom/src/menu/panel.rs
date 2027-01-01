//! Sibling overlays keep child panels out of the parent's scroll clip.
use super::{model::Item, *};
use gpui::{Bounds, Pixels, Point};

pub(super) struct Panels {
    #[cfg(any(target_os = "windows", target_os = "macos", gpui_accesskit))]
    pub label: SharedString,
    pub direction: GlassLayoutDirection,
    pub state: Entity<State>,
    pub width: Pixels,
    pub trigger_height: Pixels,
    pub window_margin: f32,
    pub position: Option<Point<Pixels>>,
    pub dark: bool,
    pub opaque: bool,
    pub surface: GlassMenuSurface,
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

// Panels can meet across their 5 pt padding. Their interactive rows should
// remain distinct even when the window is narrower than the two labels.
const OVERLAP: f32 = 5.;
pub(super) const ROW_RADIUS: f32 = 7.;
pub(super) const MARGIN: f32 = 4.;

fn panel_height(items: &[Item], row_height: Pixels) -> Pixels {
    px(10.)
        + row_height * items.len() as f32
        + px(11.) * items.iter().filter(|item| item.divider).count() as f32
}

// Fit the status window to the same measured list as the in-window popup.
#[cfg(target_os = "macos")]
pub(super) fn status_extent(window: &Window, items: &[Item]) -> gpui::Size<Pixels> {
    gpui::size(
        intrinsic_width(window, items).panel,
        panel_height(items, px(DESKTOP_ROW)),
    )
}

fn hint_width(window: &Window, item: &Item) -> Pixels {
    item.hint
        .as_ref()
        .map_or(px(0.), |s| measure(window, s) + px(20.))
}

#[derive(Default)]
struct Widths {
    panel: Pixels,
    caption: Pixels,
}

impl Widths {
    fn include(&mut self, caption: Pixels, padding: Pixels, hint: Pixels) {
        self.caption = self.caption.max(caption);
        self.panel = self.panel.max(caption + padding + hint);
    }

    fn fit_caption(
        &self,
        available: Pixels,
        label: &SharedString,
        fit: impl FnOnce() -> SharedString,
    ) -> SharedString {
        // Only narrower slots need the exact fit and ellipsis pass.
        if available >= self.caption {
            crate::label::first_line(label)
        } else {
            fit()
        }
    }
}

fn intrinsic_width(window: &Window, items: &[Item]) -> Widths {
    // AppKit reserves an arrow column even when the widest row is a leaf.
    let padding = if items.iter().any(|item| item.children().is_some()) {
        px(63.)
    } else {
        px(32.)
    };
    let mut widths = Widths::default();
    for item in items {
        widths.include(
            measure(window, &item.label),
            padding,
            hint_width(window, item),
        );
    }
    widths
}

fn panel_width(
    window: &Window,
    items: &[Item],
    minimum: Pixels,
    viewport: Pixels,
    margin: f32,
) -> Widths {
    let available = (viewport - px(2. * margin)).max(px(1.));
    let mut widths = intrinsic_width(window, items);
    widths.panel = widths.panel.max(minimum).min(available);
    let pair = available + px(OVERLAP);
    if widths.panel <= pair * 0.5 {
        return widths;
    }
    // Reserve room before the pointer reaches a branch, so opening it
    // cannot move the row under the pointer. Only measure direct children.
    let widest = items
        .iter()
        .filter_map(Item::children)
        .map(|children| intrinsic_width(window, children).panel)
        .max()
        .unwrap_or_default();
    widths.panel = widths.panel.min(pair - widest.min(pair * 0.5));
    widths
}

fn child_position(
    parent: Bounds<Pixels>,
    top: Pixels,
    preferred: Pixels,
    viewport: Pixels,
    prefer_left: bool,
) -> (Point<Pixels>, Pixels, bool) {
    let overlap = px(OVERLAP);
    let right = viewport - parent.right() - px(MARGIN) + overlap;
    let left = parent.left() - px(MARGIN) + overlap;
    // A centered trigger can leave less than half a window on either side.
    let width = preferred.min(left.max(right).max(px(1.)));
    let use_left = if left >= width && right >= width {
        prefer_left
    } else {
        right < width
    };
    let x = if use_left {
        parent.left() - width + overlap
    } else {
        parent.right() - overlap
    };
    (point(x, top - px(OVERLAP)), width, use_left)
}

// A parent remains visible as a tint over the glass after its child
// takes focus. The opaque accessibility palette keeps its solid fills.
fn parent_fill(opaque: bool, white_ink: bool) -> gpui::Rgba {
    rgba(match (opaque, white_ink) {
        (true, true) => 0x4b4b4bff,
        (true, false) => 0xd7d7d7ff,
        (false, true) => 0xffffff1c,
        (false, false) => 0x0000001a,
    })
}

impl Panels {
    pub(super) fn render(
        self,
        mut items: &[Item],
        tracking: &Tracking,
        window: &mut Window,
        cx: &mut App,
    ) -> Vec<gpui::Div> {
        let mut panels = Vec::with_capacity(tracking.path.len() + 1);
        #[cfg(any(target_os = "windows", target_os = "macos", gpui_accesskit))]
        let mut label = &self.label;
        let state = &self.state;
        let (dark, opaque, accent) = (self.dark, self.opaque, self.accent);
        let viewport = window.viewport_size();
        let rtl = self.direction.is_rtl();
        let mut left = rtl;
        #[cfg(any(target_os = "windows", target_os = "macos", gpui_accesskit))]
        let focus = state.read(cx).input().clone();
        let row_height = state.read(cx).row_height();
        let regular_glass =
            crate::can_sample_material(opaque) && crate::button::standard_contrast(window);
        // Align caption and shortcut baselines without moving the hit region,
        // keyboard selection or scroll geometry. Keep integral pixel origins.
        let scale = window.scale_factor();
        let baseline = if regular_glass {
            px((0.5 * scale).floor() / scale)
        } else {
            px(0.)
        };
        for depth in 0..=tracking.path.len() {
            let scroll = state.read(cx).scrolls[depth].clone();
            let minimum = if depth == 0 { self.width } else { px(0.) };
            let widths = panel_width(window, items, minimum, viewport.width, self.window_margin);
            let preferred = widths.panel;
            let (position, panel_width) = if depth == 0 {
                (self.position, preferred)
            } else {
                let parent = &state.read(cx).scrolls[depth - 1];
                let Some(row) = parent.bounds_for_item(tracking.path[depth - 1]) else {
                    // Consecutive key events can arrive before the parent has laid out.
                    window.request_animation_frame();
                    break;
                };
                let top = row.bottom() + parent.offset().y - row_height;
                let (origin, width, opens_left) =
                    child_position(parent.bounds(), top, preferred, viewport.width, left);
                left = opens_left;
                (Some(origin), width)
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
            let top = position.map_or(state.read(cx).trigger.top(), |point| point.y);
            let height = panel_height(items, row_height);
            let below = viewport.height
                - top
                - if position.is_some() {
                    px(self.window_margin)
                } else {
                    self.trigger_height + px(7.)
                };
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
            let reveal = if crate::pair_motion::reduced_motion(cx) {
                None
            } else {
                let s = state.read(cx);
                let source = if depth == 0 {
                    self.position.map_or(s.trigger, |origin| Bounds {
                        origin,
                        size: Default::default(),
                    })
                } else {
                    let parent = &s.scrolls[depth - 1];
                    let y = position.unwrap().y + px(OVERLAP);
                    let x = if left {
                        parent.bounds().left()
                    } else {
                        parent.bounds().right()
                    };
                    Bounds {
                        origin: point(x, y),
                        size: gpui::size(px(0.), row_height),
                    }
                };
                motion::Reveal::sample(
                    source,
                    depth > 0,
                    if depth > 0 { left } else { flip },
                    s.reveals[depth].started.elapsed(),
                    self.surface
                        .opening_time(s.touch_rows, self.position.is_some(), depth),
                )
            };
            let list_reveal = reveal.map(|frame| {
                window.request_animation_frame();
                let radius = px(self
                    .surface
                    .profile(window, cx)
                    .value(crate::GlassParameter::MenuPanelRadius));
                let ink = frame.label_opacity(scroll.bounds(), radius, row_height);
                (frame, radius, ink)
            });
            let rows_visible = list_reveal.is_none_or(|(_, _, ink)| ink > 0.);
            if state.read(cx).reveals[depth].rows_visible != rows_visible {
                state.update(cx, |s, _| s.reveals[depth].rows_visible = rows_visible);
                if rows_visible && state.read(cx).early_hover.is_some() {
                    // A slow frame can jump straight to the settled state.
                    window.request_animation_frame();
                }
            }
            let light = (regular_glass
                && depth > 0
                && tracking.focus_depth() == depth - 1
                && state.read(cx).contact.is_none())
            .then(|| {
                let parent = state.read(cx).scrolls[depth - 1].bounds();
                let x = if left {
                    parent.left() + px(OVERLAP)
                } else {
                    parent.right() - px(OVERLAP)
                };
                let edge = if dark { 0.66 } else { 0.18 };
                let transmission = 1. - self.surface.strength.clamp(0., 1.);
                let gain = list_reveal.map_or(1., |(_, _, ink)| ink);
                surface::EdgeLight {
                    at: point(x, top + px(OVERLAP)),
                    height: row_height,
                    left,
                    tint: accent.opacity(edge * (transmission * 2.).min(1.) * gain),
                }
            });
            let (panel, ink) = self.surface.panel(window, cx, reveal, light, move |w| {
                if let Some((list, i, bounds, offset, row)) = anchor
                    && (list.bounds() != bounds
                        || list.offset() != offset
                        || list.bounds_for_item(i) != row)
                {
                    // Paint runs after the new scroll bounds are available.
                    // A synchronous refresh is ignored while drawing.
                    w.request_animation_frame();
                }
            });
            let white_ink = ink.unwrap_or(dark);
            // Enabled text, disabled text and separators over the panel face.
            let [foreground, disabled, divider] = match (opaque, white_ink) {
                (true, true) => [216, 63, 36],
                (true, false) => [216, 66, 27],
                // Preserve full contrast for active commands. The standard
                // glass panel separates unavailable text from dividers.
                (false, true) if regular_glass => [255, 63, 36],
                (false, false) if regular_glass => [255, 66, 27],
                (false, true) => [255, 102, 40],
                (false, false) => [255, 77, 35],
            }
            .map(|alpha| rgba(if white_ink { 0xffffff00 | alpha } else { alpha }));
            let panel = panel
                .id(("menu-panel", depth))
                .flex()
                .flex_col()
                .occlude()
                .w(panel_width)
                .max_h(max_height)
                .when(depth == 0, |el| {
                    el.on_mouse_up_out(MouseButton::Left, move |event, _, cx| {
                        // All panels participate in a single drag, even when a
                        // child opens outside the root's hitbox.
                        if !drop_outside.read(cx).inside(&event.position) {
                            drop_outside.update(cx, |s, _| s.release_mouse());
                        }
                    })
                })
                .on_mouse_up(MouseButton::Left, move |_, _, cx| {
                    release.update(cx, |s, _| s.release_mouse());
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
            #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
            let (panel, menu_peer) = {
                let peer = window.with_id(("menu-ax", state.entity_id()), |w| {
                    w.use_keyed_state(("menu-panel", depth), cx, |w, _| {
                        crate::button_access::MenuPeer::new(w)
                    })
                });
                let owner = peer.clone();
                let name = label.clone();
                let handle = focus.clone();
                // During the reveal the menu already owns arrow keys, but
                // its commands cannot take focus until their labels appear.
                let panel_focus = depth == tracking.focus_depth()
                    && (!rows_visible || tracking.selected(depth).is_none());
                let frame = canvas(
                    |bounds, w, _| bounds.intersect(&w.content_mask().bounds),
                    move |_, bounds, w, cx| {
                        if let Some(menu) = owner.read(cx) {
                            menu.update(
                                &name,
                                bounds,
                                rows_visible,
                                panel_focus && handle.is_focused(w) && w.is_window_active(),
                            );
                        }
                    },
                )
                .absolute()
                .inset_0()
                .size_full();
                (panel.child(frame), peer)
            };
            #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
            let menu_id = state.update(cx, |s, _| {
                let ids = &mut s.menu_ids[depth];
                ids.rows
                    .resize_with(items.len(), crate::windows_access::fresh_id);
                ids.panel
            });
            #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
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
                let menu_focus = (depth == tracking.focus_depth()
                    && tracking.selected(depth).is_none())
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
                // Associate our one focus handle with the keyboard panel so its
                // highlighted command can report active descendant focus.
                .when(depth == tracking.focus_depth(), |el| {
                    el.track_focus(&focus).tab_stop(false)
                });
            let mut list = div()
                .id("menu-list")
                .flex()
                .flex_col()
                .p(px(OVERLAP))
                .w_full()
                .overflow_y_scroll()
                .track_scroll(&scroll);
            let path: Rc<[usize]> = Rc::from(&tracking.path[..depth]);
            for (i, item) in items.iter().enumerate() {
                let selected = tracking.selected(depth) == Some(i);
                let active = selected && depth == tracking.focus_depth();
                let held = state.read(cx).held(depth, i);
                let highlighted = held || (active && state.read(cx).contact.is_none());
                let enabled = item.enabled();
                let branch = item.children().is_some();
                let expanded = tracking.path.get(depth) == Some(&i);
                let on_move = state.clone();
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
                                    next.preview = false;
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
                let color = if highlighted {
                    rgba(0xffffffff)
                } else if enabled {
                    foreground
                } else {
                    disabled
                };
                let hint_width = hint_width(window, item);
                let hint = item
                    .hint
                    .as_ref()
                    .filter(|_| panel_width >= hint_width + px(60.))
                    .cloned();
                let trailing = if branch {
                    px(28.)
                } else if hint.is_some() {
                    hint_width + px(8.)
                } else {
                    px(8.)
                };
                let (start, end) = self.direction.edges(px(11.), trailing);
                let available = panel_width - px(10.) - start - end;
                let caption = widths.fit_caption(available, &item.label, || {
                    crate::label::fit_line(window, &item.label, available, px(13.), None)
                });
                let mut row = div()
                    .id(("command", i))
                    .relative()
                    .w_full()
                    .h(row_height)
                    .flex_none()
                    .rounded(px(ROW_RADIUS))
                    .pl(start)
                    .pr(end)
                    .when(rtl, |el| el.text_right())
                    .text_size(px(13.))
                    .line_height(row_height)
                    .text_color(color)
                    .when(highlighted || expanded, |el| {
                        // Only the keyboard owner gets the accent. Keep the
                        // path legible without implying several focused rows.
                        let background = if highlighted {
                            accent
                        } else {
                            parent_fill(opaque, white_ink).into()
                        };
                        el.bg(background).when(!expanded, |el| {
                            let on_leave = state.clone();
                            el.child(
                                canvas(
                                    |_, _, _| (),
                                    move |bounds, _, w, _| {
                                        // Windows can send a move at the original click
                                        // position between press and release. A stationary
                                        // pointer has not left the highlighted command.
                                        let mut pointer = w.mouse_position();
                                        w.on_mouse_event(
                                            move |event: &gpui::MouseMoveEvent, phase, _, cx| {
                                                if !phase.capture() || event.position == pointer {
                                                    return;
                                                }
                                                pointer = event.position;
                                                if !bounds.contains(&event.position) {
                                                    on_leave.update(cx, |s, cx| {
                                                        if s.contact.is_none()
                                                            && s.tracking.path.len() == depth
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
                                    let c = bounds.center() + point(px(0.), baseline);
                                    let (width, half_width, half_height) = if regular_glass {
                                        (1.7, 2., 4.1)
                                    } else {
                                        (1.5, 1.7, 3.5)
                                    };
                                    let mut arrow = PathBuilder::stroke(px(width));
                                    let tip = px(if rtl { -half_width } else { half_width });
                                    arrow.move_to(c + point(-tip, px(-half_height)));
                                    arrow.line_to(c + point(tip, px(0.)));
                                    arrow.line_to(c + point(-tip, px(half_height)));
                                    if let Ok(path) = arrow.build() {
                                        w.paint_path(path, color);
                                    }
                                },
                            )
                            .absolute()
                            .map(|el| {
                                if rtl {
                                    el.left(px(14.))
                                } else {
                                    el.right(px(14.))
                                }
                            })
                            .top_0()
                            .w(px(9.))
                            .h_full(),
                        )
                    })
                    .when_some(hint, |el, hint| {
                        el.child(
                            div()
                                .absolute()
                                .top(baseline)
                                .map(|d| {
                                    if rtl {
                                        d.left(px(10.))
                                    } else {
                                        d.right(px(10.))
                                    }
                                })
                                .whitespace_nowrap()
                                .child(hint),
                        )
                    })
                    .child(
                        div()
                            .relative()
                            .top(baseline)
                            .overflow_hidden()
                            .whitespace_nowrap()
                            .child(caption),
                    )
                    .on_mouse_move(move |event, w, cx| {
                        if !rows_visible || on_move.read(cx).contact.is_some() {
                            return;
                        }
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
                            if !rows_visible || !s.owns_input(w) {
                                s.release_mouse();
                                return;
                            }
                            let mut next = s.tracking.clone();
                            next.point(depth, enabled.then_some(i), branch);
                            next.pressed = enabled;
                            s.set(next, cx);
                            if branch {
                                s.aim = Some(aim::Aim::new(depth, event.position));
                            }
                        });
                    })
                    .on_mouse_up(MouseButton::Left, move |_, w, cx| {
                        let pressed = on_up.update(cx, |s, _| s.release_mouse() && s.owns_input(w));
                        if rows_visible
                            && pressed
                            && let Some(action) = &choose
                        {
                            action(w, cx);
                        }
                        cx.stop_propagation();
                    });
                #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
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
                        active.then(|| focus.clone()),
                        move |request, w, cx| match request.action {
                            Action::Focus if enabled && menu.read(cx).tracking.open => {
                                // UI Automation can focus a row before invoking it. Keep
                                // command capture alive until the action restores the editor.
                                crate::focus::focus(&menu.read(cx).input().clone(), w, cx);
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
                    let command = CommandFocus {
                        menu: state.clone(),
                        path: path.clone(),
                        index: i,
                    };
                    row = row.child(peer(
                        item.label.clone(),
                        focus.clone(),
                        action,
                        Some((menu_peer.clone(), command)),
                        expanded,
                        active,
                    ));
                }
                #[cfg(gpui_accesskit)]
                {
                    row = row
                        .role(gpui::Role::MenuItem)
                        .aria_label(item.label.clone())
                        .aria_disabled(!enabled)
                        // UIA withholds Invoke for selection and expansion providers,
                        // even with selected=false. These commands use Click.
                        .when(!cfg!(target_os = "windows"), |el| {
                            el.aria_selected(selected)
                        })
                        .when(active, |el| el.aria_active_descendant())
                        .when(branch, |el| {
                            el.when(!cfg!(target_os = "windows"), |el| {
                                el.aria_expanded(expanded)
                            })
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
                            el.child(div().mx(px(11.)).my(px(5.)).h(px(1.)).bg(divider))
                        })
                        .child(row),
                );
            }
            // Only the root uses a logical anchor. child_position already
            // returned a physical top-left point after fitting the window.
            let popup = anchored()
                .anchor(match (rtl && depth == 0, flip) {
                    (false, false) => Anchor::TopLeft,
                    (false, true) => Anchor::BottomLeft,
                    (true, false) => Anchor::TopRight,
                    (true, true) => Anchor::BottomRight,
                })
                .snap_to_window_with_margin(px(self.window_margin));
            let popup = match position {
                Some(point) => popup.position(point),
                None => popup.offset(point(
                    if rtl { self.width + px(5.) } else { px(-5.) },
                    if flip {
                        px(-3.)
                    } else {
                        self.trigger_height + px(3.)
                    },
                )),
            }
            .child(if let Some((frame, radius, ink)) = list_reveal {
                panel.child(motion::RevealingList(
                    list.opacity(ink).into_any_element(),
                    frame,
                    radius,
                ))
            } else {
                panel.child(list)
            });
            panels.push(
                div()
                    .absolute()
                    .top_0()
                    .left_0()
                    .child(deferred(popup).with_priority(2 + depth)),
            );
            if let Some(&index) = tracking.path.get(depth) {
                let owner = &items[index];
                #[cfg(any(target_os = "windows", target_os = "macos", gpui_accesskit))]
                {
                    label = &owner.label;
                }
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
    fn parent_highlight_tracks_the_ink_without_hiding_the_live_backdrop() {
        for white in [false, true] {
            let fill = parent_fill(false, white);
            assert!((0.09..0.12).contains(&fill.a));
            let channel = if white { 1. } else { 0. };
            assert_eq!([fill.r, fill.g, fill.b], [channel; 3]);
            assert_eq!(parent_fill(true, white).a, 1.);
        }
    }

    #[test]
    fn grouped_window_and_popup_heights_include_only_visible_separators() {
        let commands = GlassMenuItems::default()
            .separator()
            .item("Scan", |_, _| {})
            .disabled_item("Paste")
            .separator()
            .separator()
            .item("Import", |_, _| {})
            .separator();
        assert_eq!(panel_height(&commands.items, px(DESKTOP_ROW)), px(93.));
        assert_eq!(panel_height(&commands.items, px(44.)), px(153.));
    }

    #[test]
    fn a_caption_that_fits_skips_reshaping_even_when_a_shorter_row_sets_panel_width() {
        let mut widths = Widths::default();
        widths.include(px(120.), px(63.), px(0.));
        widths.include(px(80.), px(63.), px(64.));
        assert_eq!(widths.panel, px(207.));
        let label = SharedString::from("Open\r\nDetails");
        let wide = widths.fit_caption(px(120.), &label, || panic!("duplicate fitting"));
        assert_eq!(wide.as_ref(), "Open");
        let clipped = widths.fit_caption(px(119.75), &label, || "Op…".into());
        assert_eq!(clipped.as_ref(), "Op…");
        assert_eq!(label.as_ref(), "Open\r\nDetails");
    }

    #[test]
    fn panels_flip_at_a_window_edge_and_keep_the_open_direction() {
        let p = |x| Bounds::new(point(px(x), px(78.)), size(px(90.), px(140.)));
        let origin = |x, left| child_position(p(x), px(123.), px(95.), px(640.), left);
        assert_eq!(
            origin(120., false),
            (point(px(205.), px(118.)), px(95.), false)
        );
        assert_eq!(
            origin(540., false),
            (point(px(450.), px(118.)), px(95.), true)
        );
        assert_eq!(
            origin(350., true),
            (point(px(260.), px(118.)), px(95.), true)
        );
        assert_eq!(origin(4., true), (point(px(89.), px(118.)), px(95.), false));
    }

    #[test]
    fn long_submenu_uses_the_larger_free_side_without_covering_the_parent_rows() {
        for x in [4., 64., 91., 132., 178.] {
            let parent = Bounds::new(point(px(x), px(47.)), size(px(178.), px(82.)));
            let (origin, width, left) = child_position(parent, px(52.), px(300.), px(360.), false);
            assert!(origin.x >= px(4.) && origin.x + width <= px(356.));
            assert!(width >= px(92.));
            if left {
                assert_eq!(origin.x + width, parent.left() + px(5.));
            } else {
                assert_eq!(origin.x, parent.right() - px(5.));
            }
        }
    }
}
