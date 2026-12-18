use glassloom::{
    GlassButton, GlassDisclosureTableRow, GlassList, GlassListRow, GlassListSection,
    GlassListState, GlassMenu, GlassRowSize, GlassTable, GlassTableColumn, GlassTableData,
    GlassTableRow, GlassTableSelection, GlassTableState, gpui::*,
};

pub struct Recordings {
    pub stations: GlassListState,
    pub clips: GlassTableState,
    pub data: GlassTableData,
    pub size: GlassRowSize,
    pub menu: Option<GlassMenu>,
    study: bool,
}

impl Recordings {
    pub fn new(study: bool) -> Self {
        let clip = |id| {
            GlassTableRow::new(id)
                .text("name", format!("Clip {id:02}"))
                .number("seconds", 121 - id as i64)
        };
        let group = GlassDisclosureTableRow::new(clip(1), [clip(2)]);
        let data = GlassTableData::new(
            [
                GlassTableColumn::new("name", "Recording", px(201.)),
                GlassTableColumn::new("seconds", "Seconds", px(122.)).trailing(true),
            ],
            std::iter::once(GlassTableRow::from(group)).chain((3..=20).map(clip)),
        );
        Self {
            stations: GlassListState::default(),
            clips: GlassTableState::default(),
            data,
            size: GlassRowSize::Touch,
            menu: None,
            study,
        }
    }

    fn actions(
        &mut self,
        station: bool,
        id: usize,
        at: Point<Pixels>,
        w: &mut Window,
        cx: &mut Context<Self>,
    ) {
        let kind = if station { "Station" } else { "Clip" };
        if self.study {
            println!("rows menu {kind} {id}");
        }
        use GlassTableSelection::*;
        let choose = |action: Option<GlassTableSelection>| {
            let view = cx.weak_entity();
            move |_: &mut Window, cx: &mut App| {
                let _ = view.update(cx, |s, cx| {
                    s.menu = None;
                    if station {
                        s.stations.selection = action.map(|_| id);
                    } else if let Some(action) = action {
                        s.data.select_row(&mut s.clips, id, action);
                    } else {
                        s.clips.select(None);
                    }
                    if s.study {
                        match action {
                            Some(Replace) => println!("rows choose {kind} {id}"),
                            None => println!("rows choose {kind} 0"),
                            Some(action) => {
                                println!("rows {action:?} Clip {id} {:?}", s.clips.selection())
                            }
                        }
                    }
                    cx.notify();
                });
            }
        };
        let mut menu = GlassMenu::new("recording-menu", "Recording actions")
            .item(format!("Select {kind} {id:02}"), choose(Some(Replace)));
        if !station {
            menu = if self.clips.selection().contains(&id) {
                menu.item("Remove from selection", choose(Some(Remove)))
            } else {
                menu.item("Add to selection", choose(Some(Add)))
            };
            if self.clips.current().is_some() {
                menu = menu.item("Select range", choose(Some(Range)));
            }
        }
        let menu = menu.item("Clear selection", choose(None));
        self.menu = Some(menu.open_at(at, w, cx));
        cx.notify();
    }
}

impl Render for Recordings {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let station = |id| GlassListRow::new(id, format!("Station {id:02}"));
        let locations =
            std::iter::once(station(1).children([station(2)])).chain((3..=20).map(station));
        let view = cx.weak_entity();
        let station_menu = view.clone();
        let list = GlassList::new("stations", &self.stations, move |next, _, cx| {
            let _ = view.update(cx, |s, cx| {
                if s.study {
                    println!(
                        "rows station {} {}",
                        next.selection.unwrap_or(0),
                        next.is_expanded(1)
                    );
                }
                s.stations = next;
                cx.notify();
            });
        })
        .section(GlassListSection::new("Stations").rows(locations))
        .size(px(200.), px(264.))
        .row_size(self.size)
        .on_context_menu(move |id, at, w, cx| {
            let _ = station_menu.update(cx, |s, cx| s.actions(true, id, at, w, cx));
        });
        let view = cx.weak_entity();
        let reorder = view.clone();
        let clip_menu = view.clone();
        let table = GlassTable::new(
            "clips",
            "Clips",
            &self.data,
            &self.clips,
            move |next, _, cx| {
                let _ = view.update(cx, |s, cx| {
                    if s.study {
                        let sort = match next.sort() {
                            None => "manual".to_string(),
                            Some((key, desc)) => {
                                format!("{key}-{}", if desc { "desc" } else { "asc" })
                            }
                        };
                        println!(
                            "rows clip {} {} {sort}",
                            next.current().unwrap_or(0),
                            next.is_expanded(1)
                        );
                    }
                    s.clips = next;
                    cx.notify();
                });
            },
        )
        .size(px(360.), px(269.))
        .multiple_selection(true)
        .row_size(self.size)
        .on_context_menu(move |id, at, w, cx| {
            let _ = clip_menu.update(cx, |s, cx| s.actions(false, id, at, w, cx));
        })
        .on_move_rows(move |request, _, cx| {
            let _ = reorder.update(cx, |s, cx| {
                if s.study {
                    if let [row] = request.rows.as_slice() {
                        println!("rows move {row}");
                    } else {
                        println!("rows move {:?}", request.rows);
                    }
                }
                if s.data.move_rows(request) {
                    cx.notify();
                }
            });
        });
        let view = cx.weak_entity();
        let roomy = self.size == GlassRowSize::Touch;
        let density = GlassButton::toggle("spacing", "Touch spacing", roomy, move |on, _, cx| {
            let _ = view.update(cx, |s, cx| {
                s.size = if on {
                    GlassRowSize::Touch
                } else {
                    GlassRowSize::Desktop
                };
                if s.study {
                    println!("rows spacing {on}");
                }
                cx.notify();
            });
        });
        let label = |name, id: Option<usize>| {
            id.map_or_else(|| "—".to_string(), |n| format!("{name} {n:02}"))
        };
        div()
            .size_full()
            .bg(rgb(0xf2f4f5))
            .text_color(rgb(0x22364f))
            .p(px(12.))
            .flex()
            .flex_col()
            .gap(px(8.))
            .on_key_down(GlassButton::handle_tab)
            .child(
                div()
                    .flex_none()
                    .flex()
                    .items_start()
                    .gap(px(12.))
                    .child(list)
                    .child(table),
            )
            .child(
                div()
                    .flex()
                    .items_center()
                    .gap(px(48.))
                    .text_sm()
                    .child(density.in_touch_target(size(px(164.), px(44.))))
                    .child(format!(
                        "{}    ·    {}",
                        label("Station", self.stations.selection),
                        match self.clips.selection().len() {
                            0 | 1 => label("Clip", self.clips.selection().first().copied()),
                            count => format!("{count} clips selected"),
                        }
                    )),
            )
            .children(self.menu.clone())
    }
}
