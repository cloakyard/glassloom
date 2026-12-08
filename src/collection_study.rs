//! Replay the shared layout example inside an active, appearance-scoped GPUI window.
#[path = "../crates/glassloom/examples/collections/scene.rs"]
mod scene;
use gpui::{
    App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, prelude::*, px,
    size,
};
use std::{path::PathBuf, time::Duration};

struct Example(scene::Study);

impl Render for Example {
    fn render(&mut self, w: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        self.0.render(w)
    }
}

pub fn run(dir: PathBuf, dark: bool) {
    Application::new().run(move |cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(520.), px(352.)), cx);
        let handle = cx
            .open_window(
                WindowOptions {
                    titlebar: None,
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    crate::mac::set_capture_appearance(w, dark);
                    cx.new(|_| Example(scene::Study::default()))
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| {
            for name in scene::STAGES {
                handle
                    .update(cx, |view, _, cx| {
                        if name != "initial" {
                            view.0.advance();
                        }
                        cx.notify();
                    })
                    .unwrap();
                cx.background_executor()
                    .timer(Duration::from_millis(500))
                    .await;
                let capture = handle
                    .update(cx, |_, w, _| {
                        crate::mac::capture(w, &dir.join(format!("{name}.png")))
                    })
                    .unwrap();
                assert!(capture.await.unwrap());
                for (x, y) in [(44., 164.), (152., 164.), (372., 56.), (372., 160.)] {
                    for phase in [0, 2] {
                        handle
                            .update(cx, |_, w, _| {
                                crate::mac::strength_pointer(w, phase, gpui::point(px(x), px(y)))
                            })
                            .unwrap();
                        cx.background_executor()
                            .timer(Duration::from_millis(if phase == 0 { 40 } else { 80 }))
                            .await;
                    }
                }
            }
            println!("wheel replay");
            for (name, delta) in [("wheel", -48), ("reverse", 48)] {
                handle
                    .update(cx, |_, w, _| {
                        crate::mac::collection_wheel(w, 152., 164., 0, delta);
                        crate::mac::collection_wheel(w, 372., 160., delta, 0);
                    })
                    .unwrap();
                cx.background_executor()
                    .timer(Duration::from_millis(600))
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
