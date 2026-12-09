//! Replay the shared layout example inside an active, appearance-scoped GPUI window.
use gpui::{
    App, Application, Bounds, Context, Div, Render, Window, WindowBounds, WindowOptions,
    prelude::*, px, size,
};
use std::{path::PathBuf, time::Duration};

struct Example<F> {
    state: usize,
    scene: F,
}

impl<F: Fn(&Window, usize) -> Div + 'static> Render for Example<F> {
    fn render(&mut self, w: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        (self.scene)(w, self.state)
    }
}

pub fn run<F: Fn(&Window, usize) -> Div + 'static>(
    dir: PathBuf,
    dark: bool,
    states: &'static [&'static str],
    setup: impl FnOnce(&mut App) -> F + 'static,
) {
    Application::new().run(move |cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(560.), px(360.)), cx);
        let handle = cx
            .open_window(
                WindowOptions {
                    titlebar: None,
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                move |w, cx| {
                    crate::mac::set_capture_appearance(w, dark);
                    cx.new(|cx| Example {
                        state: 0,
                        scene: setup(cx),
                    })
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| {
            for (step, name) in states.iter().enumerate() {
                handle
                    .update(cx, |view, _, cx| {
                        view.state = step;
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
            }
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}
