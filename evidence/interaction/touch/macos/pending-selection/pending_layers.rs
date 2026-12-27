//! Direct swipe rows and dismissal in a bounded host. See README.md for the AppKit bridge.
mod appkit;
use appkit::{contact, tap};
use glassloom::{
    GlassLayoutDirection, GlassPopover, GlassPresentation, GlassPresentationDetent::Height,
    GlassScrollReader, GlassScrollView, GlassSwipeAction, GlassSwipeActions, gpui::*,
};
use std::{cell::Cell, rc::Rc, time::Duration};

#[derive(Clone, Copy, Debug, PartialEq)]
enum Study {
    Row,
    Sheet,
    Popover,
}

struct Host {
    study: Study,
    id: usize,
    renders: usize,
    case: &'static str,
    change: &'static str,
    log: Vec<&'static str>,
    viewport: GlassScrollReader,
    content_top: Rc<Cell<Pixels>>,
    opener: FocusHandle,
    inside: FocusHandle,
    sheet: GlassPresentation,
    popup: GlassPopover,
}
impl Host {
    fn new(study: Study, id: usize, case: &'static str, cx: &mut App) -> Self {
        Self {
            study,
            id,
            renders: 0,
            case,
            change: if case == "insert" { "removed" } else { "" },
            log: vec![],
            viewport: GlassScrollReader::new(),
            content_top: Default::default(),
            opener: cx.focus_handle(),
            inside: cx.focus_handle(),
            sheet: GlassPresentation::sheet("Details", [Height(px(176.)), Height(px(320.))])
                .reduce_motion(true),
            popup: GlassPopover::new(size(px(230.), px(144.))),
        }
    }
    fn present(&self, w: &mut Window, cx: &mut App) {
        match self.study {
            Study::Row => (),
            Study::Sheet => self.sheet.present(&self.opener, w, cx),
            Study::Popover => self.popup.present(&self.opener, &self.inside, w, cx),
        }
    }
    fn close(&self, w: &mut Window, cx: &mut App) {
        self.sheet.dismiss(w, cx);
        self.popup.dismiss(w, cx);
    }
    fn open(&self) -> bool {
        self.sheet.is_presented() || self.popup.is_presented()
    }
}

impl Render for Host {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        self.renders += 1;
        let root = div().relative().size_full().bg(rgb(0xf2f2f7));
        if self.study == Study::Row {
            if self.change == "removed" {
                return root;
            }
            let log = |label: &'static str| {
                let view = cx.weak_entity();
                move |_: &mut Window, cx: &mut App| {
                    view.update(cx, |s, cx| {
                        s.log.push(label);
                        cx.notify();
                    })
                    .unwrap()
                }
            };
            let dir = if self.case == "rtl" || self.change == "mirror" {
                GlassLayoutDirection::RightToLeft
            } else {
                GlassLayoutDirection::LeftToRight
            };
            let trailing = if self.change == "action" {
                "Remove"
            } else {
                "Archive"
            };
            let row = GlassSwipeActions::new(("row", self.id), "Journal", div().child("Journal"))
                .layout_direction(dir)
                .on_activate(log("Open"))
                .leading(GlassSwipeAction::new("Pin", log("Pin")).allows_full_swipe(true))
                .trailing(
                    GlassSwipeAction::new(trailing, log(trailing))
                        .allows_full_swipe(self.case != "manual"),
                );
            let top = self.content_top.clone();
            let content = div()
                .relative()
                .flex_none()
                .pt(px(if self.change == "shift" { 92. } else { 85. }))
                .h(px(710.))
                .child(div().w_full().h(px(72.)).child(row))
                .child(
                    canvas(move |bounds, _, _| top.set(bounds.top()), |_, _, _, _| {})
                        .absolute()
                        .top_0()
                        .size_0(),
                );
            let viewport =
                GlassScrollView::vertical(("viewport", self.id), &self.viewport, px(256.))
                    .content(px(320.), content);
            return root.child(div().absolute().left(px(35.)).top(px(45.)).child(viewport));
        }
        let anchor = self
            .popup
            .anchor(
                div()
                    .id("opener")
                    .track_focus(&self.opener)
                    .w(px(36.))
                    .h(px(32.)),
            )
            .absolute()
            .left(px(177.))
            .top(px(if self.change == "shift" { 194. } else { 28. }));
        let inside = self.inside.clone();
        let content = move || div().id("inside").track_focus(&inside).size_full();
        let root = root.child(anchor);
        if self.study == Study::Popover {
            root.child(self.popup.overlay("popup", content))
        } else {
            root.child(
                self.sheet
                    .clone()
                    .interactive_dismissal(self.change != "locked")
                    .overlay("sheet", move |_| content()),
            )
        }
    }
}

fn main() {
    let study = match std::env::args().nth(1).as_deref() {
        Some("--popover") => Study::Popover,
        Some("--sheet") => Study::Sheet,
        _ => Study::Row,
    };
    Application::new().run(move |cx| {
        let bounds = Bounds::centered(None, size(px(390.), px(420.)), cx);
        let window = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    w.set_window_title("Glassloom layers");
                    cx.new(|cx| Host::new(study, 0, "", cx))
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| replay(cx, window, study).await)
            .detach();
    });
}
async fn replay(cx: &mut AsyncApp, window: WindowHandle<Host>, study: Study) {
    let wait = |ms| Timer::after(Duration::from_millis(ms));
    wait(400).await;
    let mouse = std::env::args().any(|a| a == "--mouse");
    let input = |cx: &mut AsyncApp, phase: &std::ffi::CStr, x: f64, y: f64| {
        if !mouse {
            return contact(phase, x, y);
        }
        // Only replace the gesture under study. Setup and retries use direct taps.
        let position = point(px(x as f32), px(y as f32));
        let button = MouseButton::Left;
        let event = if phase == c"down" {
            PlatformInput::MouseDown(MouseDownEvent {
                button,
                position,
                modifiers: Default::default(),
                click_count: 1,
                first_mouse: false,
            })
        } else if phase == c"up" {
            PlatformInput::MouseUp(MouseUpEvent {
                button,
                position,
                modifiers: Default::default(),
                click_count: 1,
            })
        } else {
            PlatformInput::MouseMove(MouseMoveEvent {
                position,
                pressed_button: (phase == c"move").then_some(button),
                modifiers: Default::default(),
            })
        };
        AnyWindowHandle::from(window)
            .update(cx, |_, w, cx| {
                w.dispatch_event(event, cx);
            })
            .unwrap();
    };
    let mut passed = true;
    let cases: &[&str] = if study == Study::Row {
        &[
            "tap", "insert", "removed", "shift", "left", "right", "rtl", "manual", "reveal",
            "retreat", "cancel", "vertical", "mirror", "action", "moved", "changed", "finish",
            "escape", "edge", "swap", "restore",
        ]
    } else {
        &[
            "outside",
            "cancel",
            "insert",
            "reopen",
            "immediate",
            "inside",
            "moved",
            "boundary",
            "locked",
            "unlock",
        ]
    };
    for &case in cases {
        if mouse
            && !matches!(
                case,
                "tap"
                    | "left"
                    | "right"
                    | "rtl"
                    | "manual"
                    | "reveal"
                    | "retreat"
                    | "finish"
                    | "edge"
                    | "outside"
                    | "inside"
            )
        {
            continue;
        }
        if study == Study::Popover && matches!(case, "locked" | "unlock") {
            continue;
        }
        window
            .update(cx, |s, w, cx| {
                s.close(w, cx);
                *s = Host::new(study, s.id + 1, case, cx);
                if case == "moved" {
                    s.sheet.select(Height(px(320.)), w, cx);
                }
                if case == "unlock" {
                    s.change = "locked";
                }
                if case != "insert" {
                    s.present(w, cx);
                }
                cx.notify();
            })
            .unwrap();
        wait(130).await;
        let (x, y) = match study {
            Study::Row => (if case == "right" { 55. } else { 332. }, 165.),
            Study::Sheet => (
                190.,
                match case {
                    "inside" => 310.,
                    "moved" => 155.,
                    "boundary" => 241.,
                    _ => 136.,
                },
            ),
            Study::Popover => match case {
                "inside" | "moved" => (195., 130.),
                "boundary" => (77., 130.),
                _ => (25., 130.),
            },
        };
        let tray = matches!(case, "edge" | "swap" | "restore");
        let key = |cx: &mut AsyncApp, name: &str| {
            AnyWindowHandle::from(window)
                .update(cx, |_, w, cx| {
                    assert!(w.focused(cx).is_some());
                    w.dispatch_event(
                        PlatformInput::KeyDown(KeyDownEvent {
                            keystroke: Keystroke::parse(name).unwrap(),
                            is_held: false,
                        }),
                        cx,
                    );
                })
                .unwrap()
        };
        if tray || case == "escape" {
            tap(185., 165.);
            wait(100).await;
            window
                .update(cx, |s, _, _| {
                    assert_eq!(s.log, ["Open"]);
                    s.log.clear();
                })
                .unwrap();
            if tray {
                key(cx, "right");
                wait(110).await;
            }
        }
        let before = window.read_with(cx, |s, _| s.renders).unwrap();
        input(cx, c"down", x, y);
        if study == Study::Row && matches!(case, "moved" | "changed" | "finish" | "escape") {
            input(cx, c"move", 250., y);
            if case == "escape" {
                key(cx, "escape");
            }
        }
        let start = window
            .update(cx, |s, w, cx| {
                s.change = match case {
                    "moved" => "shift",
                    "changed" | "swap" | "restore" => "action",
                    "insert" => "",
                    _ => case,
                };
                if case == "moved" {
                    s.sheet.select(Height(px(176.)), w, cx);
                }
                if case == "reopen" {
                    s.close(w, cx);
                }
                if case == "insert" {
                    s.present(w, cx);
                }
                cx.notify();
                s.renders
            })
            .unwrap();
        wait(110).await;
        let middle = window
            .update(cx, |s, w, cx| {
                if case != "moved" && case != "swap" {
                    s.change = "";
                }
                if case == "reopen" {
                    s.present(w, cx);
                }
                cx.notify();
                s.renders
            })
            .unwrap();
        wait(110).await;
        let painted = window
            .read_with(cx, |s, _| {
                before > 0
                    && (start == before || case == "escape" && start > before)
                    && middle > start
                    && s.renders > middle
            })
            .unwrap();
        if study == Study::Row {
            let (end_x, end_y) = match case {
                "tap" | "insert" | "removed" | "shift" | "edge" | "swap" | "restore" => (x, y),
                "vertical" => (x - 2., y - 85.),
                "right" => (335., y),
                "reveal" => (x - 70., y),
                "retreat" => (x - 8., y),
                _ => (55., y),
            };
            if case == "retreat" {
                input(cx, c"move", 55., y);
            }
            if case != "finish" && (end_x, end_y) != (x, y) {
                input(cx, c"move", end_x, end_y);
            }
            wait(95).await;
            let quiet = window.read_with(cx, |s, _| s.log.is_empty()).unwrap();
            input(
                cx,
                if case == "cancel" { c"cancel" } else { c"up" },
                end_x,
                end_y,
            );
            wait(130).await;
            let held = window.read_with(cx, |s, _| s.log.clone()).unwrap();
            if matches!(case, "reveal" | "manual" | "swap" | "restore") {
                tap(324., 165.);
                wait(105).await;
            }
            let (old, scrolled) = window
                .read_with(cx, |s, _| (s.log.clone(), s.content_top.get() < px(15.)))
                .unwrap();
            if case != "vertical" {
                tap(185., 165.);
            }
            let events = window.read_with(cx, |s, _| s.log.clone()).unwrap();
            let expected = match case {
                "tap" => vec!["Open"],
                "left" | "finish" | "manual" | "reveal" | "edge" | "restore" => vec!["Archive"],
                "swap" => vec!["Remove"],
                "right" | "rtl" => vec!["Pin"],
                _ => vec![],
            };
            let mut retry = expected.clone();
            if case != "vertical" {
                retry.push("Open");
            }
            let ok = painted
                && quiet
                && held
                    == if matches!(case, "reveal" | "manual" | "swap" | "restore") {
                        vec![]
                    } else {
                        expected.clone()
                    }
                && old == expected
                && events == retry
                && scrolled == (case == "vertical");
            println!(
                "row {case} rendered={painted} quiet={quiet} lift={held:?} events={events:?} scrolled={scrolled} pass={ok}"
            );
            passed &= ok;
        } else {
            if case == "immediate" {
                window
                    .update(cx, |s, w, cx| {
                        s.close(w, cx);
                        s.present(w, cx);
                    })
                    .unwrap();
            }
            let (end_x, end_y) = if case != "boundary" {
                (x, y)
            } else if study == Study::Sheet {
                (x, y + 6.)
            } else {
                (x + 6., y)
            };
            input(
                cx,
                if case == "cancel" { c"cancel" } else { c"up" },
                end_x,
                end_y,
            );
            let open = window.read_with(cx, |s, _| s.open()).unwrap();
            window
                .update(cx, |s, w, cx| {
                    s.present(w, cx);
                    cx.notify();
                })
                .unwrap();
            wait(100).await;
            tap(22., 120.);
            let retry = window.read_with(cx, |s, _| !s.open()).unwrap();
            let ok = painted && open == (case != "outside") && retry;
            println!("{study:?} {case} rendered={painted} open={open} retry={retry} pass={ok}");
            passed &= ok;
        }
    }
    if !passed {
        std::process::exit(1);
    }
    cx.update(|cx| cx.quit()).unwrap();
}
