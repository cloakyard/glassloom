//! Replay the shared layout example inside an active, appearance-scoped GPUI window.
#[path = "../crates/glassloom/examples/adaptive/scene.rs"]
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
        let bounds = Bounds::centered(None, size(px(584.), px(364.)), cx);
        let handle = cx
            .open_window(
                WindowOptions {
                    titlebar: None,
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
            for (step, line) in scene::STEPS.lines().enumerate() {
                let name = line.split_whitespace().next().unwrap();
                handle
                    .update(cx, |view, _, cx| {
                        view.0 = step;
                        cx.notify();
                    })
                    .unwrap();
                cx.background_executor()
                    .timer(Duration::from_millis(450))
                    .await;
                let capture = handle
                    .update(cx, |_, w, _| {
                        crate::mac::capture(w, &dir.join(format!("{name}.png")))
                    })
                    .unwrap();
                assert!(capture.await.unwrap());
                for (x, y) in [(292., 66.), (152., 156.), (432., 156.), (396., 66.)] {
                    for phase in [0, 2] {
                        handle
                            .update(cx, |_, w, _| {
                                crate::mac::strength_pointer(w, phase, gpui::point(px(x), px(y)))
                            })
                            .unwrap();
                        cx.background_executor()
                            .timer(Duration::from_millis(if phase == 0 { 45 } else { 70 }))
                            .await;
                    }
                }
            }
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}
