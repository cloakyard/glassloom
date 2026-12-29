use glassloom::{
    EditTablePosition, GlassButton, GlassDisclosureTableRow, GlassMenu, GlassSurface, GlassTable,
    GlassTableColumn, GlassTableData, GlassTableGroupMove, GlassTableMoveDirection, GlassTableRow,
    GlassTableSelection, GlassTableState, GlassText,
    gpui::{
        Context, FocusHandle, FontWeight, Pixels, Point, Render, Window, div, prelude::*, px, rgb,
        size,
    },
};

fn album(id: usize, title: &'static str, genre: &'static str, tracks: i64) -> GlassTableRow {
    GlassTableRow::new(id)
        .custom("title", title, move |_, _, _| {
            div()
                .flex()
                .items_center()
                .gap(px(8.))
                .child(
                    div()
                        .flex_none()
                        .size(px(12.))
                        .rounded(px(3.))
                        .bg(rgb(0xf22e00 + (id * 16) as u32)),
                )
                .child(title)
        })
        .text("genre", genre)
        .number("tracks", tracks)
}

fn columns() -> [GlassTableColumn; 3] {
    [
        GlassTableColumn::new("title", "Title", px(242.))
            .min_width(px(154.))
            .max_width(px(334.)),
        GlassTableColumn::new("genre", "Genre", px(172.))
            .min_width(px(114.))
            .max_width(px(244.)),
        GlassTableColumn::new("tracks", "Tracks", px(109.))
            .min_width(px(84.))
            .max_width(px(194.)),
    ]
}

fn releases(removed: &std::collections::BTreeSet<usize>) -> GlassTableData {
    let keep =
        |rows: Vec<GlassTableRow>| rows.into_iter().filter(|row| !removed.contains(&row.id()));
    let live = GlassDisclosureTableRow::new(
        album(3, "Live", "Folder", 18),
        keep(vec![
            album(4, "Shore", "Ambient", 10),
            album(5, "Pine", "Folk", 8),
        ]),
    );
    let coastal = GlassDisclosureTableRow::new(
        album(2, "Coastal", "Folder", 23),
        keep(vec![live.into(), album(6, "Foam", "Jazz", 5)]),
    );
    let records = GlassDisclosureTableRow::new(
        album(1, "Records", "Folder", 32),
        keep(vec![coastal.into(), album(7, "Tide", "Electronic", 9)]),
    );
    GlassTableData::new(
        columns(),
        keep(vec![
            records.into(),
            album(8, "Drift", "Folk", 4),
            album(9, "Reed", "Ambient", 11),
        ]),
    )
}

pub struct Library {
    removed: Option<std::collections::BTreeSet<usize>>,
    data: GlassTableData,
    state: GlassTableState,
    study: bool,
    focus: Option<FocusHandle>,
    moved: bool,
    menu: Option<GlassMenu>,
}

impl Library {
    pub fn new(study: bool) -> Self {
        let mut state = GlassTableState::default();
        state.sort_by("title", false);
        let folder = GlassDisclosureTableRow::new(
            album(1, "Albums", "Folder", 18),
            [
                album(14, "Blue Hour", "Jazz", 11),
                album(15, "Echo", "Ambient", 7),
            ],
        );
        let data = GlassTableData::new(
            columns(),
            [
                folder.into(),
                album(2, "Cascade", "Ambient", 12),
                album(3, "Dawn", "Jazz", 8),
                album(4, "Fields", "Acoustic", 15),
                album(5, "Glass", "Ambient", 4),
                album(6, "Harbor", "Folk", 11),
                album(7, "Moss", "Acoustic", 7),
                album(8, "North", "Jazz", 10),
                album(9, "Orbit", "Electronic", 14),
                album(10, "Pine", "Folk", 3),
                album(11, "Rain", "Ambient", 9),
                album(12, "Surf", "Electronic", 6),
                album(13, "Wind", "Jazz", 5),
            ],
        );
        Self {
            data,
            removed: None,
            state,
            study,
            focus: None,
            moved: false,
            menu: None,
        }
    }

    pub fn nested() -> Self {
        let mut app = Self::new(false);
        app.reset_records();
        app
    }

    fn reset_records(&mut self) {
        let removed = std::collections::BTreeSet::new();
        self.data = releases(&removed);
        self.removed = Some(removed);
        self.state = GlassTableState::default();
        for id in 1..=3 {
            self.state.set_expanded(id, true);
        }
        self.moved = false;
    }

    pub fn snapshot(&self) -> serde_json::Value {
        serde_json::json!({
            "visible": self.data.visible_rows(&self.state).as_ref(),
            "selected": self.state.selection(),
            "current": self.state.current(),
            "cursor": self.data.visible_current(&self.state),
            "expanded": (1..=3).filter(|&id| self.state.is_expanded(id)).collect::<Vec<_>>(),
            "sort": self.state.sort(),
        })
    }

    fn change_records(
        &mut self,
        e: &glassloom::gpui::KeyDownEvent,
        w: &mut Window,
        cx: &mut Context<Self>,
    ) {
        if !self.focus.as_ref().is_some_and(|h| h.is_focused(w)) || e.is_held {
            return;
        }
        match e.keystroke.key.as_str() {
            "f4" => self.reset_records(),
            "delete" | "backspace" => {
                let Some(removed) = self.removed.as_mut() else {
                    return;
                };
                if self.state.selection().is_empty() {
                    return;
                }
                removed.extend(self.state.selection().iter().copied());
                let next = releases(removed);
                next.reconcile_after_removal(&self.data, &mut self.state);
                self.data = next;
            }
            _ => return,
        }
        cx.stop_propagation();
        cx.notify();
    }

    /// Start a new replay in manual order, with two siblings before the album.
    pub fn manual_pair(mut self) -> Self {
        self.state.clear_sort();
        self.data.move_to_start(3);
        self.data.move_to_start(2);
        self
    }

    fn reorder(&mut self, request: GlassTableGroupMove, cx: &mut Context<Self>) {
        let single = match request.rows.as_slice() {
            [row] => Some(*row),
            _ => None,
        };
        if self.study {
            if let Some(row) = single {
                println!("move {row} {:?} {:?}", request.parent, request.before);
            } else {
                println!(
                    "move_rows {:?} {:?} {:?}",
                    request.rows, request.parent, request.before
                );
            }
        }
        if self.data.move_rows(request) {
            self.moved = true;
            if single.is_some() {
                self.state.select(single);
            }
            cx.notify();
        }
    }

    fn grouped(&self, row: usize) -> bool {
        self.state.selection().len() > 1 && self.state.selection().contains(&row)
    }

    fn adjacent(
        &self,
        row: usize,
        direction: GlassTableMoveDirection,
    ) -> Option<GlassTableGroupMove> {
        if self.grouped(row) {
            self.data.adjacent_selection_move(&self.state, direction)
        } else {
            self.data
                .adjacent_move(&self.state, row, direction)
                .map(Into::into)
        }
    }

    fn actions(&mut self, row: usize, at: Point<Pixels>, w: &mut Window, cx: &mut Context<Self>) {
        let visible = self.state.column_visible("genre");
        let toggle = cx.weak_entity();
        let move_to_top = cx.weak_entity();
        let mut menu = GlassMenu::new("release-menu", "Release actions").item(
            if visible { "Hide Genre" } else { "Show Genre" },
            move |window, cx| {
                let _ = toggle.update(cx, |view, cx| {
                    view.menu = None;
                    // Match AppKit's backing grid. The other desktop examples
                    // share logical width preferences across display scales.
                    let scale = if cfg!(target_os = "macos") {
                        window.scale_factor()
                    } else {
                        1.
                    };
                    view.data
                        .toggle_column_at_scale(&mut view.state, "genre", px(560.), scale);
                    cx.notify();
                });
            },
        );
        let grouped = self.grouped(row);
        let sorted = self.state.sort().is_some();
        menu = if grouped && sorted {
            menu.item("Use manual order", move |_, cx| {
                let _ = move_to_top.update(cx, |view, cx| {
                    view.menu = None;
                    view.state.clear_sort();
                    cx.notify();
                });
            })
        } else if grouped {
            for (label, end) in [
                ("Move selection to top", false),
                ("Move selection to bottom", true),
            ] {
                let host = cx.weak_entity();
                let request = move |view: &Self| {
                    let range = view.data.selection_position(&view.state)?;
                    view.data
                        .selection_move_to(&view.state, if end { range.max_start } else { 1 })
                };
                menu = if request(self).is_some() {
                    menu.item(label, move |_, cx| {
                        let _ = host.update(cx, |view, cx| {
                            view.menu = None;
                            if let Some(op) = request(view) {
                                view.reorder(op, cx);
                            }
                            cx.notify();
                        });
                    })
                } else {
                    menu.disabled_item(label)
                };
            }
            menu
        } else if sorted || self.adjacent(row, GlassTableMoveDirection::Up).is_some() {
            menu.item("Move to top", move |_, cx| {
                let _ = move_to_top.update(cx, |view, cx| {
                    view.menu = None;
                    view.moved = view.data.move_to_start(row);
                    view.state.clear_sort();
                    view.state.select(Some(row));
                    cx.notify();
                });
            })
        } else {
            menu.disabled_item("Move to top")
        };
        if w.is_touch_hold() {
            use GlassTableSelection::*;
            let select = |action| {
                let view = cx.weak_entity();
                move |_: &mut Window, cx: &mut glassloom::gpui::App| {
                    let _ = view.update(cx, |s, cx| {
                        s.menu = None;
                        s.moved = false;
                        s.data.select_row(&mut s.state, row, action);
                        cx.notify();
                    });
                }
            };
            menu = if self.state.selection().contains(&row) {
                menu.item("Remove from selection", select(Remove))
            } else {
                menu.item("Add to selection", select(Add))
            };
            if self.state.current().is_some() {
                menu = menu.item("Select range", select(Range));
            }
        }
        if self.state.sort().is_none() {
            for (label, direction) in [
                (
                    if grouped {
                        "Move selection up"
                    } else {
                        "Move up"
                    },
                    GlassTableMoveDirection::Up,
                ),
                (
                    if grouped {
                        "Move selection down"
                    } else {
                        "Move down"
                    },
                    GlassTableMoveDirection::Down,
                ),
            ] {
                let host = cx.weak_entity();
                menu = if self.adjacent(row, direction).is_some() {
                    menu.item(label, move |_, cx| {
                        let _ = host.update(cx, |view, cx| {
                            view.menu = None;
                            if let Some(request) = view.adjacent(row, direction) {
                                view.reorder(request, cx);
                            } else {
                                cx.notify();
                            }
                        });
                    })
                } else {
                    menu.disabled_item(label)
                };
            }
        }
        self.menu = Some(menu.open_at(at, w, cx));
        cx.notify();
    }
}

impl Render for Library {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        if self.removed.is_some() && std::env::var_os("GLASS_TRACE_FIXTURE").is_some() {
            println!("table state {}", self.snapshot());
        }
        let menu = cx.weak_entity();
        let reorder = cx.weak_entity();
        let view = cx.weak_entity();
        let focus = self
            .focus
            .get_or_insert_with(|| cx.focus_handle().tab_stop(true))
            .clone();
        let table = GlassTable::new(
            "music",
            "Releases",
            &self.data,
            &self.state,
            move |state, _, cx| {
                let _ = view.update(cx, |host, cx| {
                    host.moved = false;
                    host.state = state;
                    cx.notify();
                });
            },
        )
        .track_focus(&focus)
        .multiple_selection(true)
        .position_editor(true)
        .width_editor(true)
        .reorderable_columns(true)
        .on_context_menu(move |row, at, w, cx| {
            let _ = menu.update(cx, |view, cx| view.actions(row, at, w, cx));
        })
        .on_move_rows(move |request, _, cx| {
            let _ = reorder.update(cx, |view, cx| view.reorder(request, cx));
        });
        if self.study {
            let (key, desc) = self.state.sort().unwrap_or(("manual", false));
            let ids = self.data.visible_rows(&self.state);
            let widths: Vec<_> = table.column_widths().into_iter().map(f32::from).collect();
            let columns = self.data.column_order(&self.state);
            println!(
                "columns {:?}",
                columns
                    .iter()
                    .filter(|key| self.state.column_visible(key))
                    .map(|key| key.as_ref())
                    .collect::<Vec<&str>>()
            );
            println!(
                "members {:?}",
                self.state.selection().iter().collect::<Vec<_>>()
            );
            println!(
                "table {} {key} {desc} {widths:?} {ids:?}",
                self.state.current().unwrap_or(0)
            );
        }
        let (glass, foreground) =
            GlassSurface::at_strength(0.5, px(20.)).with_adaptive_foreground(window);
        let range = self.data.selection_position(&self.state);
        let count = self.state.selection().len();
        let summary = match range.and_then(|r| Some((r.current?, r.max_start + count - 1))) {
            Some((first, total)) if count == 1 => format!("Position {first} of {total}"),
            Some((first, total)) => format!("Rows {first}–{} of {total}", first + count - 1),
            None if count > 0 => format!("{count} selected"),
            None => "13 releases".to_owned(),
        };
        let action = if self.state.sort().is_some() {
            let host = cx.weak_entity();
            GlassButton::new("manual", "Manual order", move |w, cx| {
                let _ = host.update(cx, |view, cx| {
                    view.state.clear_sort();
                    cx.notify();
                });
                GlassButton::focus_for_navigation(&focus, w, cx);
            })
        } else {
            GlassButton::new("position", "Move…", move |w, cx| {
                focus.dispatch_action(&EditTablePosition, w, cx);
            })
            .disabled(
                range.is_none()
                    || !self
                        .state
                        .current()
                        .is_some_and(|id| self.state.selection().contains(&id)),
            )
        };
        let bar = div()
            .relative()
            .flex_none()
            .w_full()
            .h(px(64.))
            .bg(rgb(0x388fa3))
            .flex()
            .items_center()
            .justify_center()
            .child(
                div()
                    .absolute()
                    .left(px(396.))
                    .w(px(18.))
                    .h_full()
                    .bg(rgb(0xff9126)),
            )
            .child(
                div()
                    .relative()
                    .w(px(520.))
                    .h(px(40.))
                    .px(px(18.))
                    .flex()
                    .items_center()
                    .justify_between()
                    .text_size(px(13.))
                    .text_color(foreground)
                    .child(glass)
                    .child(div().font_weight(FontWeight::SEMIBOLD).child("Library"))
                    .child(GlassText::new("order", summary).announce_changes(self.moved))
                    .child(
                        action
                            .on_shared_surface(size(px(116.), px(32.)))
                            .in_touch_target(size(px(120.), px(44.))),
                    ),
            );
        div()
            .relative()
            .flex()
            .flex_col()
            .size_full()
            .on_key_down(GlassButton::handle_tab)
            .when(self.removed.is_some(), |el| {
                el.on_key_down(cx.listener(Self::change_records))
            })
            .child(bar)
            .child(table)
            .children(self.menu.clone())
    }
}
