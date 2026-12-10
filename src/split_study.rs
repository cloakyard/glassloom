//! Replay the shared layout example inside an active, appearance-scoped GPUI window.
#[path = "../crates/glassloom/examples/splits/scene.rs"]
mod scene;
use gpui::{
    App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, prelude::*, px,
    size,
};
use std::{path::PathBuf, time::Duration};

struct Example;

impl Render for Example {
    fn render(&mut self, w: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        scene::study(w)
    }
}

pub fn run(dir: PathBuf, dark: bool) {
    Application::new().run(move |cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(448.), px(352.)), cx);
        let handle = cx
            .open_window(
                WindowOptions {
                    titlebar: None,
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    crate::mac::set_capture_appearance(w, dark);
                    cx.new(|_| Example)
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| {
            cx.background_executor()
                .timer(Duration::from_millis(650))
                .await;
            for step in include_str!("../reference/interaction/splits.steps").lines() {
                let mut fields = step.split_whitespace();
                let name = fields.next().unwrap();
                let coords = fields
                    .map(|x| x.parse::<f32>().unwrap())
                    .collect::<Vec<_>>();
                if let &[x, y, u, v] = coords.as_slice() {
                    for (phase, a, b) in [
                        (0, x, y),
                        (1, (x + u) / 2., (y + v) / 2.),
                        (1, u, v),
                        (2, u, v),
                    ] {
                        handle
                            .update(cx, |_, w, _| {
                                crate::mac::strength_pointer(w, phase, gpui::point(px(a), px(b)))
                            })
                            .unwrap();
                        cx.background_executor()
                            .timer(Duration::from_millis(60))
                            .await;
                    }
                }
                cx.background_executor()
                    .timer(Duration::from_millis(300))
                    .await;
                let capture = handle
                    .update(cx, |_, w, _| {
                        crate::mac::capture(w, &dir.join(format!("{name}.png")))
                    })
                    .unwrap();
                assert!(capture.await.unwrap());
            }
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}
