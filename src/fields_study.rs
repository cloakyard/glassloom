//! Replay the shared fields example inside an active, appearance-scoped GPUI window.
#[path = "../crates/glassloom/examples/fields/scene.rs"]
mod scene;
use gpui::{App, Bounds, WindowBounds, WindowOptions, prelude::*, px, size};
use std::{path::PathBuf, time::Duration};

pub fn run(dir: PathBuf, dark: bool, flag: &str) {
    let steps = match flag {
        "--capture-editing" => include_str!("../reference/interaction/editing.steps"),
        "--capture-typography" => include_str!("../reference/interaction/typography.steps"),
        _ => include_str!("../reference/interaction/fields.steps"),
    };
    gpui_platform::application().run(move |cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(416.), px(206.)), cx);
        let handle = cx
            .open_window_sync(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    crate::mac::set_capture_appearance(w, dark);
                    cx.new(|cx| scene::Example::new(w, cx, true))
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| {
            let mut states = String::new();
            for line in steps.lines() {
                let mut fields = line.split_whitespace();
                let name = fields.next().unwrap();
                match fields.collect::<Vec<_>>().as_slice() {
                    ["sample", sample] => {
                        handle
                            .update(cx, |view, _, cx| {
                                view.sample(&sample.replace('_', " "), cx);
                            })
                            .unwrap();
                    }
                    args @ ([_, _] | [_, _, _]) => {
                        let (action, x, end) = match args {
                            [x, y] => ("click", x, y),
                            [kind, x, y] => (*kind, x, y),
                            _ => unreachable!(),
                        };
                        let (x, end) = (x.parse::<f32>().unwrap(), end.parse::<f32>().unwrap());
                        let mut events = Vec::new();
                        if action == "drag" {
                            events.extend([
                                (0, x, 83., 1),
                                (1, (x + end) * 0.5, 83., 1),
                                (1, end, 83., 1),
                                (2, end, 83., 1),
                            ]);
                        } else {
                            let count = match action {
                                "click" => 1,
                                "double" => 2,
                                "triple" => 3,
                                _ => panic!("Invalid click"),
                            };
                            for click in 1..=count {
                                events.extend([(0, x, end, click), (2, x, end, click)]);
                            }
                        }
                        for (phase, x, y, count) in events {
                            let point = gpui::point(px(x), px(y));
                            handle
                                .update(cx, |_, w, _| {
                                    crate::mac::pointer_clicks(w, phase, point, count)
                                })
                                .unwrap();
                            cx.background_executor()
                                .timer(Duration::from_millis(60))
                                .await;
                        }
                    }
                    [key] => {
                        handle
                            .update(cx, |_, w, cx| {
                                let input = if *key == "digit" {
                                    let seed = std::time::SystemTime::now()
                                        .duration_since(std::time::UNIX_EPOCH)
                                        .unwrap()
                                        .subsec_nanos();
                                    (1 + seed % 4).to_string()
                                } else {
                                    key.replace("mod-", "cmd-")
                                };
                                w.dispatch_keystroke(
                                    gpui::Keystroke::parse_with_os(&input, cx.platform_info().os)
                                        .unwrap(),
                                    cx,
                                )
                            })
                            .unwrap();
                    }
                    [] => (),
                    _ => panic!("Invalid fields step"),
                }
                cx.background_executor()
                    .timer(Duration::from_millis(350))
                    .await;
                let capture = handle
                    .update(cx, |view, w, cx| {
                        states.push_str(&format!("{name} {}\n", view.status(w, cx)));
                        crate::mac::capture(w, &dir.join(format!("{name}.png")))
                    })
                    .unwrap();
                assert!(capture.await.unwrap());
            }
            std::fs::write(dir.join("states.txt"), states).unwrap();
            cx.update(|cx| cx.quit());
        })
        .detach();
    });
}
