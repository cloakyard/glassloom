use super::*;

/// Keep the physical height constant as a finger catches a moving table.
/// Independently rounding the two ends of a fractional thumb made the
/// 60.056 pt thumb in the touch example grow by a pixel midway down.
pub(super) struct ScrollThumb {
    pub top: Pixels,
    pub height: Pixels,
    pub travel: Pixels,
}

impl Layout {
    pub(super) fn thumb(
        self,
        body: Pixels,
        limit: Pixels,
        offset: Pixels,
        scale: f32,
    ) -> Option<ScrollThumb> {
        let track = body + px(TOP - 6.);
        if track <= px(24.) || limit <= px(0.) {
            return None;
        }
        let snap = |value: Pixels| (value * scale).round() / scale;
        let start = px(self.header + 3.);
        let fraction = f32::from(body + px(TOP)) / f32::from(body + limit + px(TOP));
        let height = snap(
            (track * fraction + px(TOP))
                .max(px(24.))
                .min(track - px(1.)),
        );
        // Use the same physical endpoints for dragging and painting.
        let travel = snap(start + track) - snap(start) - height;
        let top = snap(snap(start) + travel * (f32::from(offset) / f32::from(limit)));
        (travel > px(0.)).then_some(ScrollThumb {
            top,
            height,
            travel,
        })
    }
}

fn sort_indicator(descending: bool) -> impl IntoElement + use<> {
    canvas(
        |_, _, _| (),
        move |bounds, _, w, _| {
            let mut path = gpui::PathBuilder::stroke(px(1.));
            let sign: f32 = if descending { -1. } else { 1. };
            let p = |x, y: f32| bounds.center() + point(px(x), px(y * sign));
            path.move_to(p(-3., 1.5));
            path.line_to(p(0., -1.5));
            path.line_to(p(3., 1.5));
            if let Ok(path) = path.build() {
                w.paint_path(path, rgb(0x888888));
            }
        },
    )
    .size(px(10.))
}

impl View {
    pub(super) fn header(self: &Rc<Self>, cx: &App) -> impl IntoElement + use<> {
        let rule = rgb(if self.dark { 0x414141 } else { 0xe5e5e5 });
        let sort = self.live.read(cx).state.sort();
        let mut header = crate::GlassTextStyle::SUBHEADLINE
            .metrics(div())
            .w_full()
            .flex_none()
            .h(px(self.layout.header))
            .flex()
            .items_center()
            .pl(px(LEFT))
            .border_b_1()
            .border_color(rule)
            .child(
                div()
                    .absolute()
                    .left(px(LEFT - 1.))
                    .w(px(1.))
                    .h(px(16.))
                    .bg(rule),
            );
        for (i, slot) in self.slots.iter().enumerate() {
            let column = &self.data.columns()[slot.index];
            let key = column.key.clone();
            let direction = sort
                .filter(|(id, _)| *id == key.as_ref())
                .map(|(_, desc)| desc);
            let mut cell = div()
                .id(key.clone())
                .relative()
                .flex_none()
                .h_full()
                .w(slot.width)
                .flex()
                .items_center()
                .justify_between()
                .pl(px(if Some(i) == self.primary {
                    self.layout.disclosure + 2.
                } else {
                    10.
                }))
                .pr(px(5.))
                .when(direction.is_some(), |el| {
                    el.font_weight(FontWeight::SEMIBOLD)
                })
                .child(div().min_w_0().truncate().child(column.title.clone()))
                .when_some(direction, |el, desc| el.child(sort_indicator(desc)))
                .child(div().absolute().right_0().w(px(1.)).h(px(16.)).bg(rule));
            let handle = self.live.read(cx).headers.get(&key).cloned();
            let focused = self.header_focus.as_ref() == Some(&key);
            if let Some(handle) = &handle {
                cell = cell
                    .track_focus(handle)
                    .when(focused, |el| {
                        el.child(
                            div()
                                .absolute()
                                .inset_0()
                                .rounded(px(5.))
                                .border_2()
                                .border_color(rgb(0x007aff)),
                        )
                    })
                    .when(self.reorderable, |el| {
                        el.child(self.touch_header(i, Target::Column(key.clone(), direction)))
                    });
            }
            let editable = self.width_editor && i + 1 < self.slots.len();
            if editable {
                let mouse = self.clone();
                let touch = self.clone();
                cell = cell
                    .on_mouse_down(MouseButton::Right, move |_, w, cx| {
                        if mouse.open_width(i, w, cx) {
                            w.prevent_default();
                            cx.stop_propagation();
                        }
                    })
                    .child(self.taps.hold_on(
                        Target::Column(key.clone(), direction),
                        px(0.),
                        move |_, w, cx| {
                            touch.open_width(i, w, cx);
                        },
                    ));
            }
            if column.sortable || self.reorderable || editable {
                let sortable = column.sortable;
                let view = self.clone();
                let click_key = key.clone();
                let touch = view.clone();
                let sort_key = key.clone();
                cell = cell
                    .child(self.taps.region(
                        Target::Column(key.clone(), direction),
                        move |_, w, cx| {
                            if sortable {
                                touch.sort(&sort_key, w, cx);
                            }
                        },
                    ))
                    .on_mouse_down(MouseButton::Left, move |e, w, cx| {
                        if w.is_touch_tap() {
                            return;
                        }
                        w.prevent_default();
                        cx.stop_propagation();
                        if view.reorderable {
                            view.begin_header(i, e.position, false, w, cx);
                        } else if sortable {
                            view.sort(&click_key, w, cx);
                        }
                    });
            }
            #[cfg(any(gpui_accesskit, target_os = "windows", target_os = "macos"))]
            let label = match direction {
                Some(true) => format!("{}, descending", column.title),
                Some(false) => format!("{}, ascending", column.title),
                None => column.title.to_string(),
            };
            #[cfg(any(gpui_accesskit, target_os = "windows", target_os = "macos"))]
            let label = if focused {
                // Restoring focus after Apply or Cancel should report the
                // fitted width, never a draft or a rejected host change.
                let location = format!("{label}, column {} of {}", i + 1, self.slots.len());
                if self.width_editor {
                    format!("{location}, {} points wide", f32::from(slot.width))
                } else {
                    location
                }
            } else {
                label
            };
            #[cfg(gpui_accesskit)]
            let cell = cell
                .role(gpui::Role::ColumnHeader)
                .aria_label(label)
                .aria_column_index(i)
                .when(column.sortable, |el| {
                    let view = self.clone();
                    el.on_a11y_action(gpui::AccessibleAction::Click, move |_, w, cx| {
                        view.sort(&key, w, cx)
                    })
                });
            #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
            let cell = {
                use crate::windows_access::*;
                let mut node = Node::new(Role::ColumnHeader);
                node.set_label(label);
                node.set_column_index(i);
                let sortable = column.sortable;
                if sortable {
                    node.add_action(Action::Click);
                }
                let view = self.clone();
                if handle.is_some() {
                    node.add_action(Action::Focus);
                }
                cell.child(control(
                    None,
                    Some(self.node),
                    node,
                    handle.clone(),
                    move |action, w, cx| {
                        if action.action == Action::Focus
                            && let Some(h) = &handle
                        {
                            focus::focus(h, w, cx);
                        } else if sortable && action.action == Action::Click {
                            view.sort(&key, w, cx);
                        }
                    },
                ))
            };
            #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
            let cell = cell.child(self.outline.part(
                crate::outline_access::Part::Column {
                    source: slot.index,
                    index: i,
                    sortable: column.sortable,
                    focused,
                },
                label.into(),
            ));
            header = header.child(cell);
        }
        // Install the handles after the headers so both sides of a separator
        // belong to its drag target rather than initiating a sort.
        let mut x = px(LEFT);
        for (index, slot) in self
            .slots
            .iter()
            .take(self.slots.len().saturating_sub(1))
            .enumerate()
        {
            x += slot.width;
            let view = self.clone();
            header = header.child(
                div()
                    .id(("separator", index))
                    .absolute()
                    .top_0()
                    .left(x - px(4.))
                    .h_full()
                    .w(px(8.))
                    .occlude()
                    .cursor(CursorStyle::ResizeColumn)
                    .child(self.touch_separator(index))
                    .when(self.width_editor, |el| {
                        let tap = self.clone();
                        let key = self.data.columns()[slot.index].key.clone();
                        el.child(self.taps.region(Target::Divider(key), move |_, w, cx| {
                            tap.open_width(index, w, cx);
                        }))
                    })
                    .on_mouse_down(MouseButton::Left, move |event, w, cx| {
                        w.prevent_default();
                        cx.stop_propagation();
                        if w.is_touch_tap() {
                            return;
                        }
                        view.focus(w, cx);
                        view.live.update(cx, |live, _| {
                            live.drag = Some(Drag::Column(Resize {
                                data: view.data.clone(),
                                original: live.state.widths().clone(),
                                index,
                                x: event.position.x,
                                slots: view.slots.clone(),
                            }))
                        });
                    }),
            );
        }
        header
    }

    pub(super) fn scrollbar(
        self: &Rc<Self>,
        count: usize,
        reader: &GlassScrollReader,
        scale: f32,
    ) -> Option<impl IntoElement + use<>> {
        let limit = self.layout.limit(count, self.body);
        let offset = reader.vertical_offset().clamp(px(0.), limit);
        let ScrollThumb {
            top,
            height,
            travel,
        } = self.layout.thumb(self.body, limit, offset, scale)?;
        let view = self.clone();
        Some(
            div()
                .id("scroll-thumb")
                .absolute()
                .right(px(3.))
                .top(top)
                .w(px(11.))
                .h(height)
                .rounded(px(5.5))
                .bg(rgb(if self.dark { 0x9f9f9f } else { 0x7a7a7a }))
                .on_mouse_down(MouseButton::Left, move |e, w, cx| {
                    w.prevent_default();
                    cx.stop_propagation();
                    if w.is_touch_tap() {
                        return;
                    }
                    view.focus(w, cx);
                    view.live.update(cx, |live, _| {
                        live.drag = Some(Drag::Scroll(ThumbDrag {
                            y: e.position.y,
                            offset,
                            limit,
                            travel,
                        }));
                    });
                }),
        )
    }

    fn disclosure(
        self: &Rc<Self>,
        id: usize,
        open: bool,
        highlighted: bool,
        title: SharedString,
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))] parent: crate::windows_access::NodeId,
    ) -> impl IntoElement + use<> {
        let trigger = self.clone();
        let touch = self.clone();
        let color = if highlighted {
            0xffffff
        } else if self.dark {
            0x999999
        } else {
            0x808080
        };
        let button = div()
            .id("toggle")
            .relative()
            .flex_none()
            .w(px(self.layout.disclosure))
            .h_full()
            .flex()
            .justify_center()
            .items_center()
            .child(crate::list::chevron(open, rgb(color).into()))
            .child(
                self.taps
                    .region(Target::Disclosure(id, open), move |_, w, cx| {
                        touch.disclose(id, w, cx)
                    }),
            )
            .on_mouse_down(MouseButton::Left, move |_, w, cx| {
                if w.is_touch_tap() {
                    return;
                }
                w.prevent_default();
                cx.stop_propagation();
                trigger.disclose(id, w, cx);
            });
        #[cfg(any(gpui_accesskit, target_os = "windows"))]
        let label = format!("{} {title}", if open { "Collapse" } else { "Expand" });
        #[cfg(gpui_accesskit)]
        let button = {
            let view = self.clone();
            button
                .role(gpui::Role::Button)
                .aria_label(label)
                .aria_expanded(open)
                .on_a11y_action(gpui::AccessibleAction::Click, move |_, w, cx| {
                    view.disclose(id, w, cx)
                })
        };
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let button = {
            use crate::windows_access::*;
            let mut node = Node::new(Role::Button);
            node.set_label(label);
            node.add_action(Action::Click);
            let view = self.clone();
            button.relative().child(control(
                None,
                Some(parent),
                node,
                None,
                move |action, w, cx| {
                    if action.action == Action::Click {
                        view.disclose(id, w, cx);
                    }
                },
            ))
        };
        #[cfg(not(any(gpui_accesskit, target_os = "windows")))]
        let _ = title;
        button
    }

    pub(super) fn row_title(&self, id: usize) -> SharedString {
        let item = self.data.item(id);
        self.primary
            .and_then(|i| self.slots.get(i))
            .and_then(|slot| item.row.cells.get(&self.data.columns()[slot.index].key))
            .map(|cell| cell.label.clone())
            .unwrap_or_default()
    }

    pub(super) fn row(
        self: &Rc<Self>,
        id: usize,
        index: usize,
        w: &mut Window,
        cx: &mut App,
    ) -> impl IntoElement + use<> {
        let item = self.data.item(id);
        let state = &self.live.read(cx).state;
        let selected = state.selection().contains(&id);
        let cursor = state.current() == Some(id);
        let open = state.is_expanded(id);
        let branch = item.branch;
        let active = selected && self.active;
        let bg = match (selected, self.dark, index % 2) {
            (true, _, _) => crate::collection::opaque_selection(self.dark, active),
            (_, true, 0) => 0x1e1e1e,
            (_, false, 0) => 0xffffff,
            (_, true, _) => 0x292929,
            (_, false, _) => 0xf5f5f5,
        };
        let title = self.row_title(id);
        let tap = self.clone();
        let mut row = div()
            .id(id)
            .relative()
            .size_full()
            .flex()
            .items_center()
            .rounded(px(8.))
            .bg(rgb(bg))
            .when(active, |el| el.text_color(rgb(0xffffff)))
            .child(self.taps.region(Target::Row(id), move |mods, w, cx| {
                tap.select(id, mods, w, cx)
            }));
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let row_id = crate::windows_access::node_id(("row", id), w, cx);
        for (i, slot) in self.slots.iter().enumerate() {
            let col = &self.data.columns()[slot.index];
            let cell = item.row.cells.get(&col.key);
            let mut el = div()
                .id(col.key.clone())
                .relative()
                .w(slot.width)
                .h_full()
                .flex_none()
                .flex()
                .items_center()
                .overflow_hidden()
                .pr(px(if self.grips && i + 1 == self.slots.len() {
                    self.layout.row + 6.
                } else {
                    6.
                }))
                .pl(px(if Some(i) == self.primary {
                    item.depth as f32 * 13.
                } else {
                    8.
                }));
            if Some(i) == self.primary {
                el = if branch {
                    el.child(self.disclosure(
                        id,
                        open,
                        active,
                        title.clone(),
                        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
                        row_id,
                    ))
                } else {
                    el.child(div().flex_none().w(px(self.layout.disclosure)))
                };
            }
            let mut content = div()
                .flex_1()
                .min_w_0()
                .truncate()
                .when(col.trailing, |el| el.text_right());
            if let Some(cell) = cell {
                content = if let Some(build) = &cell.build {
                    content.child(build(active, w, cx))
                } else {
                    content.child(cell.label.clone())
                };
            }
            #[cfg(gpui_accesskit)]
            let content = content
                .id("cell")
                .role(gpui::Role::Cell)
                .aria_column_index(i)
                .when_some(cell, |el, c| el.aria_label(c.label.clone()));
            #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
            let content = {
                use crate::windows_access::*;
                let mut node = Node::new(Role::Cell);
                if let Some(cell) = cell {
                    node.set_label(cell.label.to_string());
                }
                node.set_column_index(i);
                node.set_row_index(index);
                content
                    .relative()
                    .child(control(None, Some(row_id), node, None, |_, _, _| {}))
            };
            #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
            let el = el.child(self.outline.part(
                crate::outline_access::Part::Cell {
                    row: id,
                    source: slot.index,
                    index: i,
                },
                cell.map(|c| c.label.clone()).unwrap_or_default(),
            ));
            row = row.child(el.child(content));
        }
        let has_grip = self.grips && self.data.has_siblings(id);
        if has_grip {
            row = row.child(self.grip(id, index, active));
        }
        if let Some(menu) = &self.menu {
            let grip = px(if has_grip { self.layout.row } else { 0. });
            row =
                row.child(
                    self.taps
                        .hold(id, grip, self.live.read(cx).focus.clone(), menu.clone()),
                );
            let open_menu = menu.clone();
            let view = self.clone();
            row = row.on_mouse_down(MouseButton::Right, move |e, w, cx| {
                w.prevent_default();
                cx.stop_propagation();
                view.focus(w, cx);
                open_menu(id, e.position, w, cx);
            });
        }
        if cursor && (self.menu.is_some() || self.on_move.is_some()) {
            let live = self.live.clone();
            row = row.child(
                canvas(
                    |_, _, _| (),
                    move |bounds, _, _, cx| {
                        live.update(cx, |s, _| s.active_at = Some((id, bounds.center())));
                    },
                )
                .absolute()
                .size_full(),
            );
        }
        #[cfg(gpui_accesskit)]
        let row = {
            let view = self.clone();
            row.role(gpui::Role::Row)
                .aria_label(title)
                .aria_level(item.depth + 1)
                .aria_row_index(index)
                .aria_selected(selected)
                .when(self.visible_current == Some(id) && self.active, |el| {
                    el.aria_active_descendant()
                })
                .when(branch, |el| el.aria_expanded(open))
                .on_a11y_action(gpui::AccessibleAction::Click, move |_, w, cx| {
                    view.select(id, Modifiers::default(), w, cx)
                })
        };
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let row = {
            use crate::windows_access::*;
            // AccessKit Windows 0.29 exposes SelectionItem for TreeItem,
            // but not Row. Preserve the grid owner, cells and row index.
            let mut node = Node::new(Role::TreeItem);
            node.set_role_description("row");
            node.set_label(title.to_string());
            node.set_row_index(index);
            node.set_selected(selected);
            node.set_level(item.depth + 1);
            if branch {
                node.set_expanded(open);
            }
            node.add_action(Action::Click);
            let view = self.clone();
            row.child(control(
                Some(row_id),
                Some(self.node),
                node,
                None,
                move |action, w, cx| {
                    if action.action == Action::Click {
                        view.select(id, Modifiers::default(), w, cx);
                    }
                },
            ))
        };
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let row = row.child(self.outline.part(
            crate::outline_access::Part::Row {
                index,
                menu: self.menu.is_some(),
            },
            title,
        ));
        let view = self.clone();
        row.on_mouse_down(MouseButton::Left, move |e, w, cx| {
            if w.is_touch_tap() {
                return;
            }
            w.prevent_default();
            cx.stop_propagation();
            let plain = e.modifiers == Modifiers::default();
            if plain && view.moves_selection(&view.live.read(cx).state, id) {
                // Keep the selection until release distinguishes a click from a drag.
                view.focus(w, cx);
            } else {
                view.select(id, e.modifiers, w, cx);
            }
            if view.on_move.is_some() && plain {
                view.begin_move(id, index, e.position.y, false, cx);
            }
        })
    }
}
