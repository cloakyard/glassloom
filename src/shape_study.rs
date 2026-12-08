//! Replay the shared shape example inside an active, appearance-scoped GPUI window.
#[path = "../crates/glassloom/examples/shapes/scene.rs"]
mod scene;
use gpui::{
    App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, prelude::*, px,
    size,
};
use std::{path::PathBuf, time::Duration};

struct Example(usize);

impl Render for Example {
    fn render(&mut self, w: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        scene::study(w, self.0)
    }
}

pub fn run(dir: PathBuf, dark: bool) {
    Application::new().run(move |cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(520.), px(352.)), cx);
        let handle = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    crate::mac::set_capture_appearance(w, dark);
                    cx.new(|_| Example(0))
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| {
            let mut frames = ["wide", "tall", "border", "curves", "circular"]
                .into_iter()
                .map(str::to_owned)
                .collect::<Vec<_>>();
            for mode in ["shift", "control"] {
                frames.extend((0..scene::SHIFTS.len()).map(|i| format!("{mode}-{i}")));
            }
            assert_eq!(frames.len(), scene::STATES);
            frames.push("restored".into());
            for (index, name) in frames.into_iter().enumerate() {
                let state = index % scene::STATES;
                handle
                    .update(cx, |view, _, cx| {
                        view.0 = state;
                        cx.notify();
                    })
                    .unwrap();
                cx.background_executor()
                    .timer(Duration::from_millis(800))
                    .await;
                let capture = handle
                    .update(cx, |_, w, _| {
                        crate::mac::capture(w, &dir.join(format!("{name}.png")))
                    })
                    .unwrap();
                assert!(capture.await.unwrap());
            }
            for line in include_str!("../reference/interaction/shapes.points").lines() {
                let (x, y) = line.split_once(' ').unwrap();
                let position = gpui::point(px(x.parse().unwrap()), px(y.parse().unwrap()));
                for phase in [0, 2] {
                    handle
                        .update(cx, |_, w, _| {
                            crate::mac::strength_pointer(w, phase, position)
                        })
                        .unwrap();
                    cx.background_executor()
                        .timer(Duration::from_millis(if phase == 0 { 70 } else { 85 }))
                        .await;
                }
            }
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}
