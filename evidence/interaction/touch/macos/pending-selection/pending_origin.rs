//! Isolated macOS AppKit replay. Link the repository's DirectTouch.m as in README.md.
use glassloom::{GlassSegmentedPicker, GlassSlider, GlassSwitch, gpui::*};
mod appkit;
use appkit::{contact, tap};
use std::time::Duration;

#[derive(Default)]
struct Host {
    expanded: bool,
    disabled: bool,
    removed: bool,
    switch: bool,
    picker: usize,
    level: f64,
    resized: bool,
    levels: Vec<f64>,
    edits: Vec<bool>,
    renders: usize,
    switches: Vec<bool>,
    picks: Vec<usize>,
}

impl Render for Host {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        self.renders += 1;
        let view = cx.weak_entity();
        let switch = GlassSwitch::new("alerts", "Alerts", self.switch, move |v, _, cx| {
            view.update(cx, |s, cx| {
                s.switches.push(v);
                s.switch = v;
                cx.notify();
            })
            .unwrap();
        })
        .reduce_motion(true);
        let view = cx.weak_entity();
        let picker = GlassSegmentedPicker::new(
            "range",
            "Range",
            ["Near", "Mid", "Far"],
            self.picker,
            move |v, _, cx| {
                view.update(cx, |s, cx| {
                    s.picks.push(v);
                    s.picker = v;
                    cx.notify();
                })
                .unwrap();
            },
        );
        let switch = switch.disabled(self.disabled);
        let picker = picker.disabled(self.disabled);
        let area = size(px(80.), px(44.));
        let switch = if self.expanded {
            switch.in_touch_target(area).into_any_element()
        } else {
            switch.into_any_element()
        };
        let picker = if self.expanded {
            picker.touch_targets(area)
        } else {
            picker
        };
        let view = cx.weak_entity();
        let edit = view.clone();
        let slider = GlassSlider::new("level", "Level", 0.0..=100., self.level, move |v, _, cx| {
            view.update(cx, |s, cx| {
                s.levels.push(v);
                s.level = v;
                cx.notify();
            })
            .unwrap();
        })
        .step(10.)
        .ticks(false)
        .disabled(self.disabled)
        .reduce_motion(true)
        .on_editing_change(move |v, _, cx| edit.update(cx, |s, _| s.edits.push(v)).unwrap());
        let width = if self.resized { 200. } else { 240. };
        let row = |y| div().absolute().left(px(40.)).top(px(y));
        let root = div().size_full();
        if self.removed {
            return root;
        }
        root.relative()
            .bg(rgb(0xf2f2f7))
            .child(row(40.).child(switch))
            .child(row(95.).child(picker))
            .child(row(165.).w(px(width)).child(slider))
    }
}

fn main() {
    let expanded = std::env::args().any(|a| a == "--expanded");
    Application::new().run(move |cx| {
        let bounds = Bounds::centered(None, size(px(360.), px(260.)), cx);
        let window = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    w.set_window_title("Glassloom pending direct contacts");
                    cx.new(|_| Host {
                        expanded,
                        ..Host::default()
                    })
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| replay(cx, window, expanded).await)
            .detach();
    });
}

async fn replay(cx: &mut AsyncApp, window: WindowHandle<Host>, expanded: bool) {
    let wait = |ms| Timer::after(Duration::from_millis(ms));
    wait(460).await;
    let (sx, sy, a, b, y) = if expanded {
        (80., 62., 80., 160., 117.)
    } else {
        (66., 52., 60., 111., 107.)
    };
    println!("expanded={expanded}");

    let mut passed = true;
    for (target, x, y, to) in [
        ("switch", sx - 15., sy, sx + 15.),
        ("picker", b, y, b + if expanded { 80. } else { 50. }),
        ("slider", 160., 178., 224.),
    ] {
        if expanded && target == "slider" {
            continue;
        }
        for kind in ["drag", "tap"] {
            for case in ["control", "ack", "disable", "remove", "correct", "resize"] {
                if case == "resize" && target != "slider" {
                    continue;
                }
                window
                    .update(cx, |s, _, cx| {
                        *s = Host {
                            expanded,
                            level: 50.,
                            ..Host::default()
                        };
                        cx.notify();
                    })
                    .unwrap();
                wait(100).await;
                let before = window.read_with(cx, |s, _| s.renders).unwrap();
                // Request a first change and re-grip before the host renders it.
                let (x, to) = if case == "ack" {
                    match target {
                        "switch" => {
                            tap(x, y);
                            (to, x)
                        }
                        "picker" => {
                            tap(to, y);
                            (x, a)
                        }
                        _ => {
                            tap(94., y);
                            (x, to)
                        }
                    }
                } else {
                    (x, to)
                };
                contact(c"down", x, y);
                let start = window
                    .update(cx, |s, _, cx| {
                        s.disabled = case == "disable";
                        s.removed = case == "remove";
                        s.resized = case == "resize";
                        if case == "correct" {
                            match target {
                                "switch" => s.switch = true,
                                "picker" => s.picker = 1,
                                _ => s.level = 40.,
                            }
                        }
                        cx.notify();
                        s.renders
                    })
                    .unwrap();
                wait(110).await;
                let interrupted = window
                    .update(cx, |s, _, cx| {
                        s.disabled = false;
                        s.removed = false;
                        s.resized = false;
                        cx.notify();
                        s.renders
                    })
                    .unwrap();
                wait(110).await;
                let painted = window
                    .read_with(cx, |s, _| {
                        before > 0
                            && start == before
                            && interrupted > start
                            && s.renders > interrupted
                    })
                    .unwrap();
                let end = if kind == "drag" { to } else { x };
                if kind == "drag" {
                    contact(c"move", end, y);
                }
                contact(c"up", end, y);
                let old = window
                    .read_with(cx, |s, _| {
                        let clean = if case == "ack" {
                            match target {
                                "switch" => s.switches == [true, false],
                                "picker" => s.picks == [2, if kind == "drag" { 0 } else { 1 }],
                                _ => {
                                    s.edits == [true, false, true, false]
                                        && s.levels == [20., if kind == "drag" { 80. } else { 50. }]
                                }
                            }
                        } else if case == "control" {
                            match target {
                                "switch" => s.switches == [true],
                                "picker" => s.picks == [if kind == "drag" { 2 } else { 1 }],
                                _ => {
                                    s.edits == [true, false]
                                        && if kind == "drag" {
                                            s.levels == [80.]
                                        } else {
                                            s.levels.is_empty()
                                        }
                                }
                            }
                        } else {
                            s.switches.is_empty()
                                && s.picks.is_empty()
                                && s.edits.is_empty()
                                && s.levels.is_empty()
                        };
                        (
                            clean,
                            s.renders,
                            format!(
                                "switch={:?} picker={:?} edits={:?} levels={:?}",
                                s.switches, s.picks, s.edits, s.levels
                            ),
                        )
                    })
                    .unwrap();
                // No redraw between the old lift and a fresh tap at a live target.
                let retry_x = if target == "slider" {
                    94.
                } else if target == "picker" {
                    if case == "ack" {
                        b + if expanded { 80. } else { 50. }
                    } else {
                        to
                    }
                } else {
                    x
                };
                tap(retry_x, y);
                let retry = window
                    .read_with(cx, |s, _| {
                        if s.renders != old.1 {
                            return false;
                        }
                        let expected = case == "control" || case == "correct";
                        match target {
                            "switch" => s.switch == !expected,
                            "picker" => s.picker == 2,
                            _ => s.level == 20. && s.edits.ends_with(&[true, false]),
                        }
                    })
                    .unwrap();
                let ok = painted && old.0 && retry;
                println!(
                    "{target} {kind} {case} rendered={painted} {} retry={retry} pass={ok}",
                    old.2
                );
                passed &= ok;
            }
        }
    }
    if !passed {
        std::process::exit(1);
    }
    cx.update(|cx| cx.quit()).unwrap();
}
