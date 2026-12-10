//! Replay the shared layout example inside an active, appearance-scoped GPUI window.
#[path = "../crates/glassloom/examples/stacks/scene.rs"]
mod scene;
use gpui::{
    App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, prelude::*, px,
    size,
};
use std::{path::PathBuf, time::Duration};

struct Example(bool);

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
                    titlebar: None,
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    crate::mac::set_capture_appearance(w, dark);
                    cx.new(|_| Example(false))
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| {
            for name in ["wide", "compact", "restored"] {
                handle
                    .update(cx, |view, _, cx| {
                        view.0 = name == "compact";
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
            for x in [260., 244., 228., 214., 260.] {
                for phase in [0, 2] {
                    handle
                        .update(cx, |_, w, _| {
                            crate::mac::strength_pointer(w, phase, gpui::point(px(x), px(270.)))
                        })
                        .unwrap();
                    cx.background_executor()
                        .timer(Duration::from_millis(if phase == 0 { 70 } else { 150 }))
                        .await;
                }
            }
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}
