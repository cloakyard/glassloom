//! Replay the shared layout example inside an active, appearance-scoped GPUI window.
#[path = "../crates/glassloom/examples/table/scene.rs"]
pub(super) mod scene;
use gpui::{
    App, Application, Bounds, Keystroke, WindowBounds, WindowOptions, prelude::*, px, size,
};
use std::{path::PathBuf, time::Duration};

pub fn run(dir: PathBuf, dark: bool, access: bool) {
    if access {
        std::fs::write(dir.join("outline.jsonl"), []).unwrap();
    }
    Application::new().run(move |cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(560.), px(328.)), cx);
        let handle = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    crate::mac::set_capture_appearance(w, dark);
                    cx.new(|_| scene::Library::new(true))
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| {
            cx.background_executor()
                .timer(Duration::from_millis(500))
                .await;
            let positions = !access && std::env::var_os("GLASS_TABLE_POSITION").is_some();
            let study = if !access && std::env::var_os("GLASS_TABLE_COLUMNS").is_some() {
                [include_str!("../ports/table_columns.steps"), "", ""]
            } else if positions {
                [include_str!("../ports/table_positions.steps"), "", ""]
            } else {
                [
                    include_str!("../reference/interaction/table.steps"),
                    include_str!("../ports/table_edits.steps"),
                    if access {
                        ""
                    } else {
                        include_str!("../ports/table_groups.steps")
                    },
                ]
            };
            for line in study.into_iter().flat_map(str::lines) {
                let parts: Vec<_> = line.split(':').collect();
                let name = parts[0];
                let action = access.then(|| crate::outline_study::table(name)).flatten();
                if let Some((request, label)) = action {
                    handle
                        .update(cx, |_, w, _| request.invoke(w, label))
                        .unwrap();
                    // probe_outline_action queues its work on the main
                    // thread. Let it run before starting the settling timer.
                    let dispatched = handle
                        .update(cx, |_, w, _| crate::mac::capture_barrier(w))
                        .unwrap();
                    dispatched
                        .await
                        .expect("window closed before AppKit action");
                } else {
                    match &parts[..] {
                        [_] => {}
                        [_, key] => {
                            gpui::AnyWindowHandle::from(handle)
                                .update(cx, |_, w, app| {
                                    w.dispatch_keystroke(Keystroke::parse(key).unwrap(), app);
                                })
                                .unwrap();
                        }
                        [_, "invoke", command] => {
                            // Navigate through enabled commands, including the
                            // two unavailable upward moves on the first row.
                            let keys: &[&str] = match *command {
                                "Move down" | "Move to top" | "Move selection to top" => {
                                    &["down", "down", "enter"]
                                }
                                "Move up" => &["down", "down", "down", "enter"],
                                _ => unreachable!(),
                            };
                            for key in keys {
                                gpui::AnyWindowHandle::from(handle)
                                    .update(cx, |_, w, app| {
                                        w.dispatch_keystroke(Keystroke::parse(key).unwrap(), app);
                                    })
                                    .unwrap();
                                cx.background_executor()
                                    .timer(Duration::from_millis(90))
                                    .await;
                            }
                        }
                        [_, "release" | "cancel-release", x, y] => {
                            if parts[1] == "cancel-release" {
                                gpui::AnyWindowHandle::from(handle)
                                    .update(cx, |_, w, app| {
                                        w.dispatch_keystroke(
                                            Keystroke::parse("escape").unwrap(),
                                            app,
                                        );
                                    })
                                    .unwrap();
                            }
                            let pos = gpui::point(px(x.parse().unwrap()), px(y.parse().unwrap()));
                            handle
                                .update(cx, |_, w, _| crate::mac::strength_pointer(w, 2, pos))
                                .unwrap();
                        }
                        [_, x, y] | [_, "right-click", x, y] => {
                            let pos = gpui::point(px(x.parse().unwrap()), px(y.parse().unwrap()));
                            for phase in if parts.len() == 4 { [3, 4] } else { [0, 2] } {
                                handle
                                    .update(cx, |_, w, _| {
                                        crate::mac::strength_pointer(w, phase, pos)
                                    })
                                    .unwrap();
                                cx.background_executor()
                                    .timer(Duration::from_millis(70))
                                    .await;
                            }
                        }
                        [_, x, y, u, v] | [_, "cancel-drag" | "hold", x, y, u, v] => {
                            let [x, y, u, v] = [x, y, u, v].map(|s| s.parse::<f32>().unwrap());
                            for (phase, a, b) in [
                                (0, x, y),
                                (1, (x + u) / 2., (y + v) / 2.),
                                (1, u, v),
                                (2, u, v),
                            ] {
                                if phase == 2 && parts[1] == "hold" {
                                    cx.background_executor()
                                        .timer(Duration::from_millis(1100))
                                        .await;
                                    break;
                                }
                                if phase == 2 && parts[1] == "cancel-drag" {
                                    gpui::AnyWindowHandle::from(handle)
                                        .update(cx, |_, w, app| {
                                            w.dispatch_keystroke(
                                                Keystroke::parse("escape").unwrap(),
                                                app,
                                            );
                                        })
                                        .unwrap();
                                    cx.background_executor()
                                        .timer(Duration::from_millis(80))
                                        .await;
                                }
                                handle
                                    .update(cx, |_, w, _| {
                                        crate::mac::strength_pointer(
                                            w,
                                            phase,
                                            gpui::point(px(a), px(b)),
                                        )
                                    })
                                    .unwrap();
                                cx.background_executor()
                                    .timer(Duration::from_millis(60))
                                    .await;
                            }
                        }
                        _ => panic!("unexpected table step"),
                    }
                }
                cx.background_executor()
                    .timer(Duration::from_millis(if action.is_some() {
                        500
                    } else {
                        240
                    }))
                    .await;
                // An AX collapse can already hide the child in the tree
                // while ScreenCaptureKit still has its selected row.
                let ready = handle
                    .update(cx, |_, w, _| crate::mac::capture_barrier(w))
                    .unwrap();
                ready.await.expect("window closed before table capture");
                let capture = handle
                    .update(cx, |_, w, _| {
                        if access {
                            crate::outline_study::record(w, &dir, name, action);
                        }
                        crate::mac::capture(w, &dir.join(format!("{name}.png")))
                    })
                    .unwrap();
                assert!(capture.await.unwrap());
                // A post-drop screenshot once showed the insertion line after
                // the host and AX order had changed. Keep the first sample and
                // check again without sending input or requesting a repaint.
                if matches!(
                    name,
                    "edge-drop" | "edge-return" | "drag" | "nested" | "branch"
                ) {
                    cx.background_executor()
                        .timer(Duration::from_millis(500))
                        .await;
                    let idle = handle
                        .update(cx, |_, w, _| {
                            crate::mac::capture(w, &dir.join(format!("{name}-idle.png")))
                        })
                        .unwrap();
                    assert!(idle.await.unwrap());
                }
                println!("frame {name}");
            }
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}
