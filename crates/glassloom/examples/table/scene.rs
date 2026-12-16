use glassloom::{
    GlassDisclosureTableRow, GlassMenu, GlassSurface, GlassTable, GlassTableColumn, GlassTableData,
    GlassTableMove, GlassTableMoveDirection, GlassTableRow, GlassTableSelection, GlassTableState,
    gpui::{Context, FontWeight, Pixels, Point, Render, Window, div, prelude::*, px, rgb},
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

pub struct Library {
    data: GlassTableData,
    state: GlassTableState,
    study: bool,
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
            ],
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
            state,
            study,
            menu: None,
        }
    }

    fn reorder(&mut self, request: GlassTableMove, cx: &mut Context<Self>) {
        if self.study {
            println!(
                "move {} {:?} {:?}",
                request.row, request.parent, request.before
            );
        }
        if self.data.move_row(request) {
            self.state.select(Some(request.row));
            cx.notify();
        }
    }

    fn actions(&mut self, row: usize, at: Point<Pixels>, w: &mut Window, cx: &mut Context<Self>) {
        let visible = self.state.column_visible("genre");
        let toggle = cx.weak_entity();
        let move_to_top = cx.weak_entity();
        let mut menu = GlassMenu::new("release-menu", "Release actions").item(
            if visible { "Hide Genre" } else { "Show Genre" },
            move |_, cx| {
                let _ = toggle.update(cx, |view, cx| {
                    view.menu = None;
                    view.data.toggle_column(&mut view.state, "genre", px(560.));
                    cx.notify();
                });
            },
        );
        let can_raise = self.state.sort().is_some()
            || self
                .data
                .adjacent_move(&self.state, row, GlassTableMoveDirection::Up)
                .is_some();
        menu = if can_raise {
            menu.item("Move to top", move |_, cx| {
                let _ = move_to_top.update(cx, |view, cx| {
                    view.menu = None;
                    view.data.move_to_start(row);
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
                ("Move up", GlassTableMoveDirection::Up),
                ("Move down", GlassTableMoveDirection::Down),
            ] {
                let host = cx.weak_entity();
                menu = if self
                    .data
                    .adjacent_move(&self.state, row, direction)
                    .is_some()
                {
                    menu.item(label, move |_, cx| {
                        let _ = host.update(cx, |view, cx| {
                            view.menu = None;
                            if let Some(request) =
                                view.data.adjacent_move(&view.state, row, direction)
                            {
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
        let menu = cx.weak_entity();
        let reorder = cx.weak_entity();
        let view = cx.weak_entity();
        let table = GlassTable::new(
            "music",
            "Releases",
            &self.data,
            &self.state,
            move |state, _, cx| {
                let _ = view.update(cx, |host, cx| {
                    host.state = state;
                    cx.notify();
                });
            },
        )
        .multiple_selection(true)
        .on_context_menu(move |row, at, w, cx| {
            let _ = menu.update(cx, |view, cx| view.actions(row, at, w, cx));
        })
        .on_move(move |request, _, cx| {
            let _ = reorder.update(cx, |view, cx| view.reorder(request, cx));
        });
        if self.study {
            let (key, desc) = self.state.sort().unwrap_or(("manual", false));
            let ids = self.data.visible_rows(&self.state);
            let widths: Vec<_> = table.column_widths().into_iter().map(f32::from).collect();
            println!(
                "table {} {key} {desc} {widths:?} {ids:?}",
                self.state.current().unwrap_or(0)
            );
        }
        let (glass, foreground) =
            GlassSurface::at_strength(0.5, px(20.)).with_adaptive_foreground(window);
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
                    .child("13 releases"),
            );
        div()
            .relative()
            .flex()
            .flex_col()
            .size_full()
            .child(bar)
            .child(table)
            .children(self.menu.clone())
    }
}
