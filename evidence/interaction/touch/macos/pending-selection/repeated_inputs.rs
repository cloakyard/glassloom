//! AppKit control replay. See the reproduction steps in README.md.
mod appkit;
use appkit::{contact, tap};
use glassloom::{CheckState, GlassButton, GlassCheckbox, GlassStepper, gpui::*};
use std::time::Duration;

#[derive(Default)]
struct Host {
    expanded: bool,
    count: f64,
    choices: [CheckState; 2],
    reject: bool,
    silent: bool,
    repeat: bool,
    disabled: bool,
    renders: usize,
    counts: Vec<f64>,
    toggles: [Vec<bool>; 2],
}

impl Render for Host {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        self.renders += 1;
        let view = cx.weak_entity();
        let stepper = GlassStepper::new(
            "units",
            "Units",
            0.0..=7.,
            self.count,
            move |next, _, cx| {
                view.update(cx, |s, cx| {
                    s.counts.push(next);
                    if !s.reject {
                        s.count = next;
                    }
                    if !s.silent {
                        cx.notify();
                    }
                })
                .unwrap();
            },
        )
        .step(3.)
        .touch_repeat(self.repeat)
        .disabled(self.disabled);
        let toggle = |index: usize| {
            let view = cx.weak_entity();
            move |next: bool, _: &mut Window, cx: &mut App| {
                view.update(cx, |s, cx| {
                    s.toggles[index].push(next);
                    if !s.reject {
                        s.choices[index] = next.into();
                    }
                    if !s.silent {
                        cx.notify();
                    }
                })
                .unwrap();
            }
        };
        let check = GlassCheckbox::new("check", "Check", self.choices[0], toggle(0))
            .labels_hidden(true)
            .disabled(self.disabled);
        let button = GlassButton::toggle("toggle", "Check", self.choices[1], toggle(1))
            .disabled(self.disabled);
        let stepper = if self.expanded {
            stepper
                .in_touch_target(size(px(44.), px(88.)))
                .into_any_element()
        } else {
            stepper.into_any_element()
        };
        let check = if self.expanded {
            check
                .in_touch_target(size(px(44.), px(44.)))
                .into_any_element()
        } else {
            check.into_any_element()
        };
        let button = if self.expanded {
            button
                .in_touch_target(size(px(120.), px(44.)))
                .into_any_element()
        } else {
            button.into_any_element()
        };
        let row = |left, top| div().absolute().left(px(left)).top(px(top));
        div()
            .size_full()
            .relative()
            .bg(rgb(0xf2f2f7))
            .child(row(40., 40.).child(stepper))
            .child(row(125., 40.).child(check))
            .child(row(125., 115.).child(button))
    }
}

fn main() {
    let expanded = std::env::args().any(|a| a == "--expanded");
    Application::new().run(move |cx| {
        let bounds = Bounds::centered(None, size(px(340.), px(225.)), cx);
        let window = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    w.set_window_title("Glassloom repeated direct contacts");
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
    use CheckState::*;
    let wait = |ms| Timer::after(Duration::from_millis(ms));
    wait(460).await;
    let (x, up, down, check, button) = if expanded {
        (62., 62., 106., (147., 62.), (185., 137.))
    } else {
        (50., 46., 60., (133., 48.), (155., 129.))
    };
    println!("expanded={expanded}");
    let mut passed = true;
    for case in [
        "rendered",
        "queued",
        "plain",
        "reverse",
        "upper",
        "spaced_hold",
        "lower_hold",
        "upper_hold",
        "cancel",
        "declined",
        "silent",
        "disabled",
    ] {
        let upper = case.starts_with("upper");
        let count = if upper { 7. } else { 0. };
        let choice = match case {
            "upper" => On,
            "reverse" => Off,
            _ => Mixed,
        };
        let declined = matches!(case, "declined" | "silent");
        let disabled = case == "disabled";
        window
            .update(cx, |s, _, cx| {
                *s = Host {
                    expanded,
                    count,
                    choices: [choice; 2],
                    reject: declined,
                    silent: case == "silent",
                    repeat: case != "plain",
                    disabled,
                    ..Host::default()
                };
                cx.notify();
            })
            .unwrap();
        wait(120).await;
        let start = window.read_with(cx, |s, _| s.renders).unwrap();
        let (first, opposite) = if upper { (down, up) } else { (up, down) };
        tap(x, first);
        for (a, b) in [check, button] {
            tap(a, b);
        }
        let separate = matches!(case, "rendered" | "spaced_hold") || declined;
        if separate {
            wait(120).await;
        }
        let mut mid = window.read_with(cx, |s, _| s.renders).unwrap();
        let hold = case.ends_with("_hold");
        let mut before_lift = None;
        let mut timing = start > 0 && (mid > start) == separate;
        if hold {
            contact(c"down", x, opposite);
            timing &= window.read_with(cx, |s, _| s.renders == mid).unwrap();
            wait(740).await;
            before_lift = Some(window.read_with(cx, |s, _| s.counts.clone()).unwrap());
            contact(c"up", x, opposite);
        } else if case == "cancel" {
            for (a, b) in [(x, opposite), check, button] {
                contact(c"down", a, b);
                contact(c"cancel", a, b);
            }
        } else {
            if matches!(case, "rendered" | "queued" | "plain") {
                for i in 0..3 {
                    tap(x, first);
                    if case == "rendered" && i < 2 {
                        wait(120).await;
                        let frame = window.read_with(cx, |s, _| s.renders).unwrap();
                        timing &= frame > mid;
                        mid = frame;
                    }
                }
            } else {
                tap(x, if declined { first } else { opposite });
            }
            for (a, b) in [check, button] {
                tap(a, b);
            }
        }
        if !hold {
            timing &= window.read_with(cx, |s, _| s.renders == mid).unwrap();
        }
        wait(120).await;
        passed &= window
            .read_with(cx, |s, _| {
                timing &= disabled || s.renders > mid;
                let (counts, toggles) = match case {
                    "rendered" | "queued" | "plain" => (vec![3., 6., 7.], vec![true, false]),
                    "upper" => (vec![6., 7.], vec![false, true]),
                    "reverse" => (vec![3., 0.], vec![true, false]),
                    "spaced_hold" | "lower_hold" => (vec![3., 0.], vec![true]),
                    "upper_hold" => (vec![6., 7.], vec![true]),
                    "cancel" => (vec![3.], vec![true]),
                    "declined" | "silent" => (vec![3., 3.], vec![true, true]),
                    "disabled" => (vec![], vec![]),
                    _ => unreachable!(),
                };
                let expected = if declined || disabled {
                    (count, choice)
                } else {
                    (*counts.last().unwrap(), (*toggles.last().unwrap()).into())
                };
                let step = s.counts == counts
                    && s.count == expected.0
                    && before_lift.as_ref().is_none_or(|v| *v == counts);
                let boxes = [0, 1].map(|i| s.toggles[i] == toggles && s.choices[i] == expected.1);
                let ok = timing && step && boxes == [true, true];
                let before = before_lift.as_deref().unwrap_or_default();
                let values = &s.counts;
                let [checks, buttons] = &s.toggles;
                println!(
                    "{case} timing={timing} steps={values:?} held={before:?} \
                      check={checks:?} button={buttons:?} pass={ok}"
                );
                ok
            })
            .unwrap();
    }
    if !passed {
        std::process::exit(1);
    }
    cx.update(|cx| cx.quit()).unwrap();
}
