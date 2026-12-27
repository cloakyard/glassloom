//! Sheet detents and pull to refresh. See README.md for the AppKit bridge.
#[allow(dead_code)]
mod appkit;
use appkit::contact;
use glassloom::gpui::prelude::FluentBuilder;
use glassloom::{
    GlassPresentation, GlassPresentationDetent::Height, GlassRefreshable, GlassScrollReader,
    GlassScrollView, GlassSwipeAction, GlassSwipeActions, gpui::*,
};
use std::{
    cell::{Cell, RefCell},
    rc::Rc,
    time::Duration,
};
#[derive(Clone, Copy, PartialEq)]
enum Study {
    Sheet,
    Pull,
}
struct Host {
    study: Study,
    id: usize,
    opener: FocusHandle,
    sheet: GlassPresentation,
    value: Rc<Cell<i32>>,
    actions: Rc<RefCell<Vec<i32>>>,
    top: Rc<Cell<Pixels>>,
    reader: GlassScrollReader,
    state: &'static str,
    nested: bool,
    renders: usize,
}
impl Host {
    fn new(study: Study, id: usize, cx: &mut App) -> Self {
        let actions = Rc::new(RefCell::new(vec![]));
        let log = actions.clone();
        let sheet = GlassPresentation::sheet(
            "Journal",
            [Height(px(240.)), Height(px(120.)), Height(px(360.))],
        )
        .reduce_motion(true)
        .on_change(move |next, _, _| {
            let Height(v) = next else { unreachable!() };
            log.borrow_mut().push(f32::from(v) as i32);
        });
        Self {
            study,
            id,
            opener: cx.focus_handle(),
            sheet,
            actions,
            value: Default::default(),
            top: Default::default(),
            reader: GlassScrollReader::new(),
            state: "",
            nested: false,
            renders: 0,
        }
    }
}
impl Render for Host {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        self.renders += 1;
        let root = div()
            .relative()
            .size_full()
            .bg(rgb(0xf2f2f7))
            .child(div().id("opener").track_focus(&self.opener));
        let value = self.value.clone();
        if self.study == Study::Sheet {
            return root.child(self.sheet.overlay("sheet", move |layout| {
                value.set(f32::from(layout.height).round() as i32);
                div().size_full()
            }));
        }
        if self.state == "removed" {
            return root;
        }
        let top = self.top.clone();
        let content = div().relative().flex_none().h(px(730.)).child(
            canvas(move |bounds, _, _| top.set(bounds.top()), |_, _, _, _| {})
                .absolute()
                .top_0()
                .size_0(),
        );
        let tap = self.actions.clone();
        let swipe = self.actions.clone();
        let content = content.when(self.nested, |el| {
            el.child(
                div().absolute().top(px(60.)).w_full().h(px(72.)).child(
                    GlassSwipeActions::new(
                        ("messages", self.id),
                        "Messages",
                        div().child("Messages"),
                    )
                    .on_activate(move |_, _| tap.borrow_mut().push(2))
                    .trailing(
                        GlassSwipeAction::new("Archive", move |_, _| swipe.borrow_mut().push(3))
                            .allows_full_swipe(true),
                    ),
                ),
            )
        });
        let host = GlassScrollView::vertical(("scroll", self.id), &self.reader, px(280.))
            .content(px(320.), content);
        let actions = self.actions.clone();
        let refresh = GlassRefreshable::new(
            ("pull", self.id),
            move |amount| {
                value.set((100. * amount).round() as i32);
                host
            },
            move |_, _| actions.borrow_mut().push(1),
        )
        .enabled(self.state != "disabled")
        .threshold(px(if self.state == "threshold" { 120. } else { 64. }));
        root.child(
            div()
                .absolute()
                .left(px(35.))
                .top(px(if self.state == "shift" { 74. } else { 60. }))
                .w(px(320.))
                .h(px(280.))
                .child(refresh),
        )
    }
}
fn main() {
    let study = if std::env::args().any(|s| s == "--pull") {
        Study::Pull
    } else {
        Study::Sheet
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
                    w.set_window_title("Glassloom pulls");
                    cx.new(|cx| Host::new(study, 0, cx))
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
    wait(380).await;
    let mouse = std::env::args().any(|a| a == "--mouse");
    let input = |cx: &mut AsyncApp, phase: &std::ffi::CStr, x: f64, y: f64| {
        if !mouse {
            return contact(phase, x, y);
        }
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
    if study == Study::Sheet {
        for name in [
            "tap",
            "up",
            "down",
            "short",
            "tiny",
            "finish",
            "reverse",
            "retreat",
            "cancel",
            "coalesced",
            "reset",
            "select",
            "reopen",
            "immediate",
            "escape",
            "step",
            "horizontal",
            "regrip",
            "queued",
            "pending",
            "insert",
        ] {
            if mouse && matches!(name, "insert") {
                continue;
            }
            window
                .update(cx, |s, w, cx| {
                    s.sheet.dismiss(w, cx);
                    *s = Host::new(study, s.id + 1, cx);
                    if name != "insert" {
                        s.sheet.present(&s.opener, w, cx);
                    }
                    cx.notify();
                })
                .unwrap();
            wait(120).await;
            let key = |cx: &mut AsyncApp, name: &str| {
                AnyWindowHandle::from(window)
                    .update(cx, |_, w, cx| {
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
            let stage = |cx: &AsyncApp| {
                window
                    .read_with(cx, |s, _| {
                        (
                            s.value.get(),
                            s.actions.borrow().clone(),
                            s.sheet.is_presented(),
                            s.renders,
                        )
                    })
                    .unwrap()
            };
            let start = stage(cx);
            if name == "queued" {
                window
                    .update(cx, |s, w, cx| {
                        s.sheet.dismiss(w, cx);
                        s.sheet.present(&s.opener, w, cx);
                    })
                    .unwrap();
            }
            input(cx, c"down", 195., 194.);
            let shift = match name {
                "tap" | "coalesced" | "insert" | "horizontal" | "pending" => 0,
                "tiny" => 4,
                "short" | "finish" => 32,
                "down" => -92,
                _ => 92,
            };
            if name == "horizontal" {
                input(cx, c"move", 335., 194.);
            }
            if shift != 0 {
                input(cx, c"move", 195., 194. - f64::from(shift));
            }
            if name == "queued" {
                // Finish the entire gesture against the old painted frame.
                input(cx, c"up", 195., 194. - f64::from(shift));
                assert_eq!(stage(cx).3, start.3);
            }
            wait(110).await;
            let held = stage(cx);
            match name {
                "escape" => key(cx, "escape"),
                "step" => key(cx, "down"),
                "reset" | "select" | "reopen" | "insert" | "pending" => window
                    .update(cx, |s, w, cx| {
                        match name {
                            "reopen" => {
                                s.sheet.dismiss(w, cx);
                                s.sheet.present(&s.opener, w, cx);
                            }
                            "insert" => s.sheet.present(&s.opener, w, cx),
                            _ => {
                                s.sheet.select(
                                    Height(px(if name == "select" { 120. } else { 240. })),
                                    w,
                                    cx,
                                );
                            }
                        }
                        cx.notify();
                    })
                    .unwrap(),
                _ => {}
            }
            let last = match name {
                "reverse" => -92,
                "retreat" => 32,
                "finish" | "coalesced" | "insert" | "pending" => 92,
                _ => shift,
            };
            if matches!(name, "reverse" | "retreat") {
                input(cx, c"move", 195., 194. - f64::from(last));
            }
            wait(84).await;
            let renders = stage(cx).3;
            if name == "immediate" {
                window
                    .update(cx, |s, w, cx| {
                        s.sheet.dismiss(w, cx);
                        s.sheet.present(&s.opener, w, cx);
                    })
                    .unwrap();
            }
            if name != "queued" {
                input(
                    cx,
                    if name == "cancel" { c"cancel" } else { c"up" },
                    if name == "horizontal" { 335. } else { 195. },
                    194. - f64::from(last),
                );
            }
            if name == "immediate" {
                assert_eq!(stage(cx).3, renders);
            }
            wait(120).await;
            if name == "regrip" {
                input(cx, c"down", 195., 74.);
                input(cx, c"move", 195., 166.);
                input(cx, c"up", 195., 166.);
                wait(90).await;
            }
            let end = stage(cx);
            let target = match name {
                "up" | "coalesced" | "finish" => vec![360],
                "down" | "select" | "step" | "reverse" => vec![120],
                "regrip" => vec![360, 240],
                _ => vec![],
            };
            let ok = start.0 == if name == "insert" { 0 } else { 240 }
                && start.3 > 0
                && held.0
                    == match name {
                        "insert" => 0,
                        "queued" => 240,
                        _ => 240 + shift,
                    }
                && held.1.is_empty()
                && end.1 == target
                && end.0 == *target.last().unwrap_or(&240)
                && end.2;
            println!(
                "sheet {name} held={} early={:?} final={} events={:?} open={} pass={ok}",
                held.0, held.1, end.0, end.1, end.2
            );
            passed &= ok;
        }
    } else {
        for name in [
            "reach",
            "short",
            "finish",
            "retreat",
            "cancel",
            "outside",
            "vertical",
            "horizontal",
            "disabled",
            "threshold",
            "shift",
            "removed",
            "late",
            "insert",
            "coalesced",
            "sideways",
            "tap-child",
            "swipe-child",
            "pull-child",
        ] {
            if mouse && (name.ends_with("-child") || matches!(name, "late" | "insert" | "vertical"))
            {
                continue;
            }
            window
                .update(cx, |s, _, cx| {
                    *s = Host::new(study, s.id + 1, cx);
                    s.nested = name.ends_with("-child");
                    s.state = match name {
                        "insert" => "removed",
                        "late" => "disabled",
                        _ => "",
                    };
                    cx.notify();
                })
                .unwrap();
            wait(105).await;
            let stage = |cx: &AsyncApp| {
                window
                    .read_with(cx, |s, _| {
                        (
                            s.value.get(),
                            s.actions.borrow().len(),
                            s.renders,
                            s.top.get(),
                        )
                    })
                    .unwrap()
            };
            let start = stage(cx);
            if name.ends_with("-child") {
                let (x, y, expected) = match name {
                    "tap-child" => (310., 155., 2),
                    "swipe-child" => (64., 155., 3),
                    _ => (310., 239., 1),
                };
                input(cx, c"down", 310., 155.);
                input(cx, c"move", x, y);
                wait(96).await;
                let held = stage(cx);
                input(cx, c"up", x, y);
                wait(105).await;
                let end = stage(cx);
                let log = window
                    .read_with(cx, |s, _| s.actions.borrow().clone())
                    .unwrap();
                let ok = held.1 == 0
                    && held.0 == if expected == 1 { 100 } else { 0 }
                    && log == [expected]
                    && end.0 == 0
                    && end.3 == px(60.);
                println!(
                    "pull {name} held={} early={} final={} actions={log:?} pass={ok}",
                    held.0, held.1, end.0
                );
                passed &= ok;
                continue;
            }
            input(cx, c"down", 195., 155.);
            let dy = match name {
                "vertical" => -75,
                "short" | "finish" | "sideways" => 32,
                "insert" | "late" | "coalesced" | "horizontal" => 0,
                _ => 84,
            };
            if name == "horizontal" {
                input(cx, c"move", 280., 155.);
            }
            if dy != 0 {
                input(cx, c"move", 195., 155. + f64::from(dy));
            }
            wait(90).await;
            let held = stage(cx);
            window
                .update(cx, |s, _, cx| {
                    s.state = name;
                    cx.notify()
                })
                .unwrap();
            wait(88).await;
            let mid = stage(cx);
            window
                .update(cx, |s, _, cx| {
                    s.state = "";
                    cx.notify()
                })
                .unwrap();
            wait(88).await;
            let ready = stage(cx);
            let (x, y) = match name {
                "outside" => (195., 365.),
                "retreat" | "short" => (195., 187.),
                "horizontal" => (280., 155.),
                "vertical" => (195., 80.),
                "sideways" => (329., 235.),
                _ => (195., 239.),
            };
            if !matches!(name, "coalesced" | "finish" | "cancel") {
                input(cx, c"move", x, y);
            }
            input(cx, if name == "cancel" { c"cancel" } else { c"up" }, x, y);
            wait(100).await;
            let end = stage(cx);
            if name != "vertical" {
                input(cx, c"down", 195., 155.);
                input(cx, c"move", 195., 230.);
                input(cx, c"up", 195., 230.);
            }
            let retry = stage(cx);
            let scrolled = end.3 < px(30.);
            let host = mid.2 > held.2 && ready.2 > mid.2;
            let ok = start.2 > 0
                && host
                && held.0
                    == match dy {
                        84 => 100,
                        32 => 50,
                        _ => 0,
                    }
                && held.1 == 0
                && end.0 == 0
                && scrolled == (name == "vertical")
                && end.1 == usize::from(matches!(name, "reach" | "finish" | "coalesced"))
                && retry.1 == end.1 + usize::from(name != "vertical");
            println!(
                "pull {name} rendered={host} held={} early={} final={} actions={} retry={} scrolled={scrolled} pass={ok}",
                held.0, held.1, end.0, end.1, retry.1
            );
            passed &= ok;
        }
    }
    if !passed {
        std::process::exit(1);
    }
    cx.update(|cx| cx.quit()).unwrap();
}
