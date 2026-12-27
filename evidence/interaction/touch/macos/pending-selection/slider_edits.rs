//! Exercise an active edit through changes in its host. Build as in README.md.
#[allow(dead_code)]
mod appkit;
use appkit::contact;
use glassloom::{
    GlassSlider,
    gpui::{prelude::*, *},
};
use std::time::Duration;

#[derive(Default)]
struct Host {
    value: f64,
    changes: Vec<f64>,
    observer: Option<u8>,
    edits: Vec<(u8, bool)>,
    disabled: bool,
    resized: bool,
    removed: bool,
    renders: usize,
}

impl Render for Host {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        self.renders += 1;
        let view = cx.weak_entity();
        let slider = GlassSlider::new(
            "slider",
            "Level",
            0.0..=100.,
            self.value,
            move |next, _, cx| {
                view.update(cx, |s, cx| {
                    s.value = next;
                    s.changes.push(next);
                    cx.notify();
                })
                .unwrap();
            },
        )
        .step(10.)
        .ticks(false)
        .disabled(self.disabled)
        .reduce_motion(true);
        let slider = if let Some(owner) = self.observer {
            let view = cx.weak_entity();
            slider.on_editing_change(move |editing, _, cx| {
                view.update(cx, |s, _| s.edits.push((owner, editing)))
                    .unwrap();
            })
        } else {
            slider
        };
        let width = if self.resized { 200. } else { 240. };
        div()
            .relative()
            .size_full()
            .bg(rgb(0xf2f2f7))
            .when(!self.removed, |el| {
                el.child(
                    div()
                        .absolute()
                        .left(px(40.))
                        .top(px(85.))
                        .w(px(width))
                        .child(slider),
                )
            })
    }
}

fn main() {
    Application::new().run(|cx| {
        let bounds = Bounds::centered(None, size(px(330.), px(205.)), cx);
        let window = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    w.set_window_title("Glassloom slider interruption");
                    cx.new(|_| Host::default())
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| replay(cx, window).await).detach();
    });
}

async fn replay(cx: &mut AsyncApp, window: WindowHandle<Host>) {
    let wait = |ms| Timer::after(Duration::from_millis(ms));
    wait(460).await;
    let mouse = std::env::args().any(|a| a == "--mouse");
    println!(
        "input={}",
        if mouse { "GPUI-mouse" } else { "AppKit-touch" }
    );
    let input = |cx: &mut AsyncApp, phase: &std::ffi::CStr, x: f64| {
        if !mouse {
            return contact(phase, x, 98.);
        }
        // Dispatch through the live GPUI listeners. An unpressed move
        // represents loss of the primary button outside the app.
        let position = point(px(x as f32), px(98.));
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
    for case in [
        "control",
        "swap",
        "detach",
        "attach",
        "correct",
        "disable",
        "resize",
        "cancel",
        "remove",
        "remove_corrected",
        "regrip",
    ] {
        window
            .update(cx, |s, _, cx| {
                *s = Host {
                    value: 50.,
                    observer: (case != "attach").then_some(1),
                    ..Host::default()
                };
                cx.notify();
            })
            .unwrap();
        wait(100).await;
        let renders = window.read_with(cx, |s, _| s.renders).unwrap();
        input(cx, c"down", 160.);
        input(cx, c"move", 224.);
        let started = window
            .read_with(cx, |s, _| s.renders == renders && s.value == 80.)
            .unwrap();
        window
            .update(cx, |s, _, cx| {
                s.observer = match case {
                    "control" => Some(1),
                    "detach" => None,
                    _ => Some(2),
                };
                s.disabled = case == "disable";
                s.resized = case == "resize";
                s.removed = case.starts_with("remove");
                if matches!(case, "correct" | "remove_corrected") {
                    s.value = 40.;
                }
                cx.notify();
            })
            .unwrap();
        wait(130).await;
        let (painted, ended) = window
            .read_with(cx, |s, _| {
                (s.renders > renders, s.edits.last() == Some(&(1, false)))
            })
            .unwrap();
        if matches!(case, "disable" | "resize" | "remove" | "remove_corrected") {
            window
                .update(cx, |s, _, cx| {
                    s.disabled = false;
                    s.removed = false;
                    s.resized = false;
                    cx.notify();
                })
                .unwrap();
            wait(100).await;
        }
        let before = window.read_with(cx, |s, _| s.renders).unwrap();
        input(cx, if case == "cancel" { c"cancel" } else { c"up" }, 94.);
        if case == "regrip" {
            input(cx, c"down", 94.);
            input(cx, c"move", 224.);
            input(cx, c"cancel", 224.);
        }
        let grouped = window.read_with(cx, |s, _| s.renders == before).unwrap();
        wait(110).await;
        let ok = window
            .read_with(cx, |s, _| {
                let expected = match case {
                    "attach" => vec![],
                    "regrip" => vec![(1, true), (1, false), (2, true), (2, false)],
                    _ => vec![(1, true), (1, false)],
                };
                let interrupt = matches!(
                    case,
                    "correct" | "disable" | "resize" | "remove" | "remove_corrected"
                );
                let value = match case {
                    "correct" | "remove_corrected" => 40.,
                    "disable" | "remove" => 80.,
                    "resize" | "cancel" | "regrip" if mouse => 80.,
                    "resize" | "cancel" => 50.,
                    _ => 20.,
                };
                let expected_values: &[f64] = match case {
                    "correct"|"remove_corrected"|"disable"|"remove"=>&[80.],
                    "resize"|"cancel" if mouse=>&[80.],
                    "resize"|"cancel"=>&[80.,50.],
                    "regrip" if mouse=>&[80.,20.,80.],
                    "regrip"=>&[80.,20.,80.,20.],
                    _=>&[80.,20.],
                };
                let ok = started && grouped && s.changes == expected_values
                    && painted
                    && ended == interrupt
                    && s.edits == expected
                    && s.value == value;
                let edits = &s.edits;
                let changes = &s.changes;
                let final_value = s.value;
                println!(
                    "{case} started={started} rendered={painted} grouped={grouped} owner_closed_before_lift={ended} \
                      edits={edits:?} changes={changes:?} final={final_value} pass={ok}"
                );
                ok
            })
            .unwrap();
        passed &= ok;
    }
    if !passed {
        std::process::exit(1);
    }
    cx.update(|cx| cx.quit()).unwrap();
}
