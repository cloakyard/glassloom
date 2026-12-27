//! Direct contact replay. Build with the AppKit bridge as described in README.md.
mod appkit;
use appkit::{contact, tap};
use glassloom::{CheckState, GlassButton, GlassCheckbox, GlassStepper, gpui::*};
use std::time::Duration;

#[derive(Default)]
struct Host {
    expanded: bool,
    disabled: bool,
    removed: bool,
    repeat: bool,
    renders: usize,
    count: f64,
    checked: CheckState,
    steps: Vec<f64>,
    toggles: Vec<bool>,
    actions: usize,
}

impl Render for Host {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        self.renders += 1;
        let root = div().size_full().relative().bg(rgb(0xf2f2f7));
        if self.removed {
            return root;
        }
        let view = cx.weak_entity();
        let step = GlassStepper::new("step", "Count", 0.0..=10., self.count, move |v, _, cx| {
            view.update(cx, |s, cx| {
                s.steps.push(v);
                s.count = v;
                cx.notify()
            })
            .unwrap();
        })
        .touch_repeat(self.repeat)
        .disabled(self.disabled);
        let view = cx.weak_entity();
        let change = move |v: bool, _: &mut Window, cx: &mut App| {
            view.update(cx, |s, cx| {
                s.toggles.push(v);
                s.checked = v.into();
                cx.notify()
            })
            .unwrap();
        };
        let check = GlassCheckbox::new("check", "Choice", self.checked, change.clone())
            .labels_hidden(true)
            .disabled(self.disabled);
        let toggle =
            GlassButton::toggle("toggle", "Toggle", self.checked, change).disabled(self.disabled);
        let view = cx.weak_entity();
        let button = GlassButton::new("apply", "Apply", move |_, cx| {
            view.update(cx, |s, cx| {
                s.actions += 1;
                cx.notify()
            })
            .unwrap();
        })
        .disabled(self.disabled);
        let row = |x, y| div().absolute().left(px(x)).top(px(y));
        let pad = |width, height| size(px(width), px(height));
        if self.expanded {
            root.child(row(40., 40.).child(step.in_touch_target(pad(44., 88.))))
                .child(row(125., 40.).child(check.in_touch_target(pad(44., 44.))))
                .child(row(125., 115.).child(toggle.in_touch_target(pad(120., 44.))))
                .child(row(125., 175.).child(button.in_touch_target(pad(120., 44.))))
        } else {
            root.child(row(40., 40.).child(step))
                .child(row(125., 40.).child(check))
                .child(row(125., 115.).child(toggle))
                .child(row(125., 175.).child(button))
        }
    }
}

fn main() {
    let expanded = std::env::args().any(|a| a == "--expanded");
    Application::new().run(move |cx| {
        let bounds = Bounds::centered(None, size(px(330.), px(255.)), cx);
        let window = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    w.set_window_title("Glassloom pending actions");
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
    wait(420).await;
    // Expanded taps land entirely in the padding.
    let [step, check, toggle, button] = if expanded {
        [(44., 46.), (128., 46.), (128., 118.), (128., 178.)]
    } else {
        [(50., 46.), (133., 48.), (155., 129.), (155., 189.)]
    };
    println!("expanded={expanded}");
    let mut passed = true;
    for (target, (x, y)) in [
        ("step", step),
        ("repeat", step),
        ("check", check),
        ("toggle", toggle),
        ("button", button),
    ] {
        let numeric = matches!(target, "step" | "repeat");
        let glass = matches!(target, "toggle" | "button");
        for case in [
            "control",
            "ack",
            "remove",
            "disable",
            "unavailable",
            "correct",
            "roundtrip",
            "mode",
            "limit",
            "hold_disable",
            "hold_remove",
        ] {
            if matches!(case, "correct" | "roundtrip") && target == "button"
                || case.starts_with("hold") && target != "repeat"
                || matches!(case, "mode" | "limit") && !numeric
            {
                continue;
            }
            window
                .update(cx, |s, _, cx| {
                    *s = Host {
                        expanded,
                        disabled: case == "unavailable",
                        repeat: target == "repeat",
                        count: if case == "limit" { 10. } else { 2. },
                        ..Host::default()
                    };
                    cx.notify()
                })
                .unwrap();
            wait(85).await;
            let start = window.read_with(cx, |s, _| s.renders).unwrap();
            if case == "ack" {
                tap(x, y);
            }
            contact(c"down", x, y);
            let down = window
                .update(cx, |s, _, cx| {
                    s.disabled = case.ends_with("disable");
                    s.removed = case.ends_with("remove");
                    if case == "limit" {
                        s.count = 2.;
                    }
                    if case == "mode" {
                        s.repeat = !s.repeat;
                    }
                    if matches!(case, "correct" | "roundtrip") {
                        s.checked = CheckState::On;
                        s.count = 6.;
                    }
                    cx.notify();
                    s.renders
                })
                .unwrap();
            wait(90).await;
            let mid = window
                .update(cx, |s, _, cx| {
                    s.disabled = false;
                    s.removed = false;
                    s.repeat = target == "repeat";
                    if case == "roundtrip" {
                        s.checked = CheckState::Off;
                        s.count = 2.;
                    }
                    cx.notify();
                    s.renders
                })
                .unwrap();
            wait(if case.starts_with("hold") { 650 } else { 90 }).await;
            contact(c"up", x, y);
            let live = case == "control" || case == "ack" || case == "disable" && glass;
            let (old, first, frame) = window
                .read_with(cx, |s, _| {
                    let timing = start > 0 && start == down && mid > down && s.renders > mid;
                    let good = if numeric {
                        s.steps
                            == if case == "ack" {
                                vec![3., 4.]
                            } else if live {
                                vec![3.]
                            } else {
                                vec![]
                            }
                    } else if target == "button" {
                        s.actions == if case == "ack" { 2 } else { usize::from(live) }
                    } else {
                        s.toggles
                            == if case == "ack" {
                                vec![true, false]
                            } else if live {
                                vec![true]
                            } else {
                                vec![]
                            }
                    };
                    let first = if numeric {
                        format!("{:?}", s.steps)
                    } else if target == "button" {
                        s.actions.to_string()
                    } else {
                        format!("{:?}", s.toggles)
                    };
                    (timing && good, first, s.renders)
                })
                .unwrap();
            tap(x, y);
            let fresh = window
                .read_with(cx, |s, _| {
                    s.renders == frame
                        && if numeric {
                            s.count
                                == if case == "correct" {
                                    7.
                                } else if case == "ack" {
                                    5.
                                } else if live {
                                    4.
                                } else {
                                    3.
                                }
                        } else if target == "button" {
                            s.actions
                                == if case == "ack" {
                                    3
                                } else {
                                    1 + usize::from(live)
                                }
                        } else {
                            s.checked
                                == CheckState::from(case == "ack" || !live && case != "correct")
                        }
                })
                .unwrap();
            let ok = old && fresh;
            println!("{target} {case} callbacks={first} retry={fresh} pass={ok}");
            passed &= ok;
        }
    }
    if !passed {
        std::process::exit(1);
    }
    cx.update(|cx| cx.quit()).unwrap();
}
