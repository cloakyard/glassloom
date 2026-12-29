//! The same cells and editing sequence as GridReference.swift.
#[path = "../crates/glassloom/examples/intrinsic_grid/scene.rs"]
mod scene;
use gpui::{App, Application, Bounds, WindowBounds, WindowOptions, point, prelude::*, px, size};
use scene::{Fields, Tiles};
use std::{path::PathBuf, time::Duration};

pub fn run(dir: PathBuf, appearance: &str) {
    let fields = appearance == "fields";
    let dark = appearance == "dark";
    Application::new().run(move |cx: &mut App| {
        let bounds = Bounds::centered(
            None,
            if fields {
                size(px(440.), px(312.))
            } else {
                size(px(520.), px(380.))
            },
            cx,
        );
        let options = WindowOptions {
            titlebar: None,
            window_bounds: Some(WindowBounds::Windowed(bounds)),
            ..Default::default()
        };
        if fields {
            cx.open_window(options, |w, cx| {
                crate::mac::set_capture_appearance(w, false);
                cx.new(|cx| Fields::new(w, cx))
            })
            .unwrap();
            cx.activate(true);
            return;
        }
        let handle = cx
            .open_window(options, |w, cx| {
                crate::mac::set_capture_appearance(w, dark);
                cx.new(|_| Tiles {
                    dark,
                    ..Default::default()
                })
            })
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| {
            for rtl in [false, true] {
                for (mode, label) in ["center", "overhang", "centered-overhang"]
                    .iter()
                    .enumerate()
                {
                    for step in ["initial", "inserted", "restored"] {
                        let name = format!("{}-{step}-{label}", if rtl { "rtl" } else { "ltr" });
                        handle
                            .update(cx, |view, _, cx| {
                                *view = Tiles {
                                    rtl,
                                    inserted: step == "inserted",
                                    mode,
                                    dark,
                                };
                                cx.notify();
                            })
                            .unwrap();
                        cx.background_executor()
                            .timer(Duration::from_millis(250))
                            .await;
                        let capture = handle
                            .update(cx, |_, w, _| {
                                crate::mac::capture(w, &dir.join(format!("{name}.png")))
                            })
                            .unwrap();
                        assert!(capture.await.unwrap());
                        let hits =
                            std::fs::read_to_string(dir.join(format!("{name}.points"))).unwrap();
                        for line in hits.lines() {
                            let (x, y) = line.split_once(' ').unwrap();
                            let p = point(
                                px(40. + x.parse::<f32>().unwrap()),
                                px(34. + y.parse::<f32>().unwrap()),
                            );
                            println!("probe {name} {line}");
                            handle
                                .update(cx, |_, w, _| {
                                    for phase in [0, 2] {
                                        crate::mac::strength_pointer(w, phase, p);
                                    }
                                })
                                .unwrap();
                            cx.background_executor()
                                .timer(Duration::from_millis(17))
                                .await;
                        }
                    }
                }
            }
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}
