//! Replay the shared search example inside an active, appearance-scoped GPUI window.
#[path = "../crates/glassloom/examples/search/scene.rs"]
mod scene;
use gpui::{App, Application, Bounds, WindowBounds, WindowOptions, prelude::*, px, size};
use std::{path::PathBuf, time::Duration};

pub fn run(dir: PathBuf, dark: bool) {
    Application::new().run(move |cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(600.), px(448.)), cx);
        let handle = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    crate::mac::set_capture_appearance(w, dark);
                    cx.new(|cx| scene::Example::new(w, cx))
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| {
            let mut states = String::new();
            for line in include_str!("../reference/interaction/search.steps").lines() {
                let mut fields = line.split_whitespace();
                let name = fields.next().unwrap();
                match fields.collect::<Vec<_>>().as_slice() {
                    [x, y] => {
                        let point = gpui::point(px(x.parse().unwrap()), px(y.parse().unwrap()));
                        for phase in [0, 2] {
                            handle
                                .update(cx, |_, w, _| crate::mac::strength_pointer(w, phase, point))
                                .unwrap();
                            cx.background_executor()
                                .timer(Duration::from_millis(75))
                                .await;
                        }
                    }
                    [key] => {
                        handle
                            .update(cx, |_, w, cx| {
                                w.dispatch_keystroke(gpui::Keystroke::parse(key).unwrap(), cx)
                            })
                            .unwrap();
                    }
                    [] => (),
                    _ => panic!("Invalid search step"),
                }
                cx.background_executor()
                    .timer(Duration::from_millis(600))
                    .await;
                let capture = handle
                    .update(cx, |view, w, cx| {
                        states.push_str(&format!("{name} {}\n", view.status(cx)));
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
