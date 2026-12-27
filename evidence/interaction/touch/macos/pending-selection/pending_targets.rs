//! AppKit menu commands and touch dividers. See README.md for the contact bridge.
mod appkit;
use appkit::{contact, tap};
use glassloom::{
    GlassControlGroup, GlassMenu, GlassRowSize, GlassTable, GlassTableColumn, GlassTableData,
    GlassTableRow, GlassTableState, GlassToolbar, GlassToolbarAction, gpui::*,
};
use std::time::Duration;

#[derive(Debug, Clone, PartialEq)]
enum Edit {
    Choose,
    Widths(f32, f32, f32),
    SortLength,
    Other,
}

struct Host {
    id: usize,
    menu: bool,
    toolbar: bool,
    change: &'static str,
    renders: usize,
    edits: Vec<Edit>,
    data: GlassTableData,
    replacement: GlassTableData,
    widths: GlassTableState,
}
impl Host {
    fn new(id: usize, menu: bool, change: &'static str) -> Self {
        let data = |title: &'static str| {
            GlassTableData::new(
                [
                    GlassTableColumn::new("name", title, px(160.)),
                    GlassTableColumn::new("length", "Length", px(100.)),
                    GlassTableColumn::new("year", "Year", px(63.)),
                ],
                [GlassTableRow::new(1).text("name", "Spring")],
            )
        };
        Self {
            id,
            menu,
            toolbar: std::env::args().any(|a| a == "--toolbar"),
            change,
            renders: 0,
            edits: vec![],
            data: data("Recording"),
            replacement: data("Movie"),
            widths: GlassTableState::default(),
        }
    }
}

impl Render for Host {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        self.renders += 1;
        let root = div().size_full().bg(rgb(0xf2f2f7)).relative();
        if self.change == "remove" {
            return root;
        }
        let view = cx.weak_entity();
        let shift = if self.change == "shift" { 6. } else { 0. };
        if self.menu {
            let choose = move |_: &mut Window, cx: &mut App| {
                view.update(cx, |s, cx| {
                    s.edits.push(Edit::Choose);
                    cx.notify();
                })
                .unwrap();
            };
            if self.toolbar {
                let key = if self.change == "swap" { "alt" } else { "one" };
                let toolbar = GlassToolbar::adaptive(
                    ("bar", self.id),
                    div(),
                    px(if self.change == "expand" { 20. } else { 280. }),
                )
                .trailing()
                .group(
                    GlassControlGroup::new("first").action(GlassToolbarAction::new(
                        key,
                        "Contours",
                        div(),
                        choose,
                    )),
                )
                .group(
                    GlassControlGroup::new("last").action(GlassToolbarAction::new(
                        "two",
                        "Soundings",
                        div(),
                        |_, _| {},
                    )),
                );
                return root.pt(px(78.)).child(toolbar);
            }
            let menu =
                GlassMenu::new(("actions", self.id), "Layers").disabled(self.change == "disable");
            let menu = match self.change {
                "empty" => menu,
                "unavailable" => menu.disabled_item("Contours"),
                "relabel" => menu.item("Label", choose),
                _ => menu.item("Contours", choose),
            };
            let menu = if self.change == "empty" {
                menu
            } else {
                menu.item("Soundings", |_, _| {})
            };
            root.flex()
                .flex_col()
                .items_center()
                .pt(px(78. + shift))
                .child(menu)
        } else {
            let mut widths = self.widths.clone();
            if self.change == "correct" {
                widths.set_width("name", px(152.));
            }
            let data = if self.change == "replace" {
                &self.replacement
            } else {
                &self.data
            };
            let table = GlassTable::new(
                ("clips", self.id),
                "Clips",
                data,
                &widths,
                move |next, _, cx| {
                    view.update(cx, |s, cx| {
                        let edit =
                            match (next.width("name"), next.width("length"), next.width("year")) {
                                (Some(a), Some(b), Some(c)) => {
                                    Edit::Widths(a.into(), b.into(), c.into())
                                }
                                _ if next.sort() == Some(("length", false)) => Edit::SortLength,
                                _ => Edit::Other,
                            };
                        s.edits.push(edit);
                        s.widths = next;
                        cx.notify();
                    })
                    .unwrap();
                },
            )
            .size(px(360.), px(220.))
            .row_size(if self.change == "spacing" {
                GlassRowSize::Desktop
            } else {
                GlassRowSize::Touch
            });
            root.pt(px(20. + shift)).child(table)
        }
    }
}

fn main() {
    let menu = std::env::args().any(|a| a == "--menu" || a == "--toolbar");
    Application::new().run(move |cx| {
        let bounds = Bounds::centered(None, size(px(360.), px(340.)), cx);
        let window = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    w.set_window_title("Glassloom contact targets");
                    cx.new(|_| Host::new(0, menu, ""))
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| replay(cx, window, menu).await)
            .detach();
    });
}

async fn replay(cx: &mut AsyncApp, window: WindowHandle<Host>, menu: bool) {
    let wait = |ms| Timer::after(Duration::from_millis(ms));
    wait(400).await;
    let toolbar = window.read_with(cx, |s, _| s.toolbar).unwrap();
    let (tx, ty, command_x, command_y) = if toolbar {
        (334., 104., 300., 156.)
    } else {
        (180., 90., 180., 132.)
    };
    let plans: &[(&str, &[&str])] = if toolbar {
        &[("trigger", &["control", "expand", "swap"])]
    } else if menu {
        &[
            (
                "trigger",
                &[
                    "control", "remove", "shift", "disable", "empty", "insert", "enable",
                    "populate",
                ],
            ),
            (
                "command",
                &[
                    "control",
                    "remove",
                    "shift",
                    "disable",
                    "unavailable",
                    "relabel",
                ],
            ),
        ]
    } else {
        &[
            (
                "before",
                &[
                    "control", "remove", "shift", "correct", "spacing", "replace", "insert",
                    "cancel", "escape", "second", "overlap",
                ],
            ),
            (
                "after",
                &[
                    "control", "remove", "shift", "correct", "spacing", "replace", "cancel",
                    "escape", "second",
                ],
            ),
        ]
    };
    let mut passed = true;
    for &(kind, cases) in plans {
        for &case in cases {
            let at_down = match case {
                "insert" => "remove",
                "enable" => "disable",
                "populate" => "empty",
                _ => "",
            };
            window
                .update(cx, |s, _, cx| {
                    *s = Host::new(s.id + 1, menu, at_down);
                    cx.notify();
                })
                .unwrap();
            wait(135).await;
            if kind == "command" {
                tap(tx, ty);
                wait(160).await;
            }
            if case == "escape" {
                tap(90., 88.);
                wait(105).await;
                window.update(cx, |s, _, _| s.edits.clear()).unwrap();
            }
            let before = window.read_with(cx, |s, _| s.renders).unwrap();
            let (x, y) = match kind {
                "trigger" => (tx, ty),
                "command" => (command_x, command_y),
                _ if case == "second" => (278., 36.),
                _ if case == "overlap" => (178., 36.),
                _ => (170., 36.),
            };
            contact(c"down", x, y);
            if kind == "after" {
                contact(c"move", x + 16., y);
            }
            if case == "escape" {
                AnyWindowHandle::from(window)
                    .update(cx, |_, w, cx| {
                        assert!(w.focused(cx).is_some());
                        w.dispatch_event(
                            PlatformInput::KeyDown(KeyDownEvent {
                                keystroke: Keystroke::parse("escape").unwrap(),
                                is_held: false,
                            }),
                            cx,
                        );
                    })
                    .unwrap();
            }
            let start = window
                .update(cx, |s, _, cx| {
                    s.change = case;
                    cx.notify();
                    s.renders
                })
                .unwrap();
            wait(120).await;
            let middle = window
                .update(cx, |s, _, cx| {
                    s.change = "";
                    cx.notify();
                    s.renders
                })
                .unwrap();
            wait(120).await;
            let painted = window
                .read_with(cx, |s, _| {
                    before > 0
                        && (start == before || case == "escape" && start > before)
                        && middle > start
                        && s.renders > middle
                })
                .unwrap();
            if menu {
                contact(c"up", x, y);
                wait(135).await;
                if kind == "trigger" {
                    tap(command_x, command_y);
                    wait(115).await;
                }
            } else if case == "overlap" {
                // A stationary tap in the extended grip can still sort the adjacent column.
                contact(c"up", x, y);
                wait(115).await;
            } else {
                contact(c"move", x + 24., y);
                if case == "cancel" {
                    contact(c"cancel", x + 24., y);
                } else {
                    contact(c"up", x + 30., y);
                }
                wait(115).await;
            }
            let old = window.read_with(cx, |s, _| s.edits.clone()).unwrap();
            if menu {
                // A cancelled command can leave its menu open. Dismiss it in empty space.
                tap(14., 300.);
                wait(105).await;
                tap(tx, ty);
                wait(135).await;
                tap(command_x, command_y);
            } else {
                // Retry inside the extended grip, beyond the eight-point mouse strip.
                let at = window
                    .read_with(cx, |s, _| {
                        s.widths.width("name").map_or(160., f32::from) as f64 + 18.
                    })
                    .unwrap();
                contact(c"down", at, y);
                contact(c"move", at - 16., y);
                contact(c"up", at - 24., y);
            }
            let edits = window.read_with(cx, |s, _| s.edits.clone()).unwrap();
            let control = case == "control";
            use Edit::*;
            let fresh = Widths(136., 100., 87.);
            let expected = if menu {
                if control {
                    vec![Choose, Choose]
                } else {
                    vec![Choose]
                }
            } else {
                match case {
                    "control" => vec![Widths(190., 85., 48.), Widths(166., 85., 72.)],
                    "second" => vec![Widths(160., 115., 48.), Widths(136., 115., 72.)],
                    "overlap" => vec![SortLength, fresh],
                    _ => vec![fresh],
                }
            };
            let pass = painted && old == expected[..expected.len() - 1] && edits == expected;
            println!("{kind} {case} rendered={painted} old={old:?} values={edits:?} pass={pass}");
            passed &= pass;
        }
    }
    if !passed {
        std::process::exit(1);
    }
    cx.update(|cx| cx.quit()).unwrap();
}
