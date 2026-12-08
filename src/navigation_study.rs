//! Replay the shared navigation example inside an active, appearance-scoped GPUI window.
#[path = "../crates/glassloom/examples/navigation/scene.rs"]
mod scene;
use gpui::{App, Application, Bounds, WindowBounds, WindowOptions, prelude::*, px, size};
use std::{path::PathBuf, time::Duration};

pub fn run(dir: PathBuf, dark: bool) {
    Application::new().run(move |cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(620.), px(400.)), cx);
        let handle = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    crate::mac::set_capture_appearance(w, dark);
                    cx.new(|_| scene::Example::default())
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| {
            let mut states = String::new();
            for line in include_str!("../reference/interaction/navigation.steps").lines() {
                let mut fields = line.split_whitespace();
                let name = fields.next().unwrap();
                let coords: Vec<_> = fields.map(|s| px(s.parse().unwrap())).collect();
                if !coords.is_empty() {
                    let start = gpui::point(coords[0], coords[1]);
                    let end = if coords.len() == 4 {
                        gpui::point(coords[2], coords[3])
                    } else {
                        start
                    };
                    for (phase, position) in [(0, start), (1, end), (2, end)] {
                        if phase == 1 && start == end {
                            continue;
                        }
                        handle
                            .update(cx, |_, w, _| {
                                crate::mac::strength_pointer(w, phase, position)
                            })
                            .unwrap();
                        cx.background_executor()
                            .timer(Duration::from_millis(80))
                            .await;
                    }
                }
                cx.background_executor()
                    .timer(Duration::from_millis(600))
                    .await;
                let capture = handle
                    .update(cx, |view, w, _| {
                        states.push_str(&format!("{name} {}\n", view.status()));
                        crate::mac::capture(w, &dir.join(format!("{name}.png")))
                    })
                    .unwrap();
                assert!(capture.await.unwrap());
            }
            std::fs::write(dir.join("states.txt"), states).unwrap();
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}
