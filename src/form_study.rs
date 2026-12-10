//! Replay the shared layout example inside an active, appearance-scoped GPUI window.
#[path = "../crates/glassloom/examples/forms/scene.rs"]
mod scene;
use gpui::{
    App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, prelude::*, px,
    size,
};
use std::{path::PathBuf, time::Duration};

struct Example(usize, bool);

impl Render for Example {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let owner = cx.weak_entity();
        scene::panel(w, self.0, self.1, move |checked, _, cx| {
            let _ = owner.update(cx, |view, cx| {
                view.1 = checked;
                println!("form hit sounds-{checked}");
                cx.notify();
            });
        })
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
                    cx.new(|_| Example(0, true))
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| {
            for (name, state) in [
                ("wide", 0),
                ("compact", 1),
                ("mirrored", 2),
                ("settings", 3),
                ("silent", 3),
                ("enabled", 3),
                ("restored", 0),
            ] {
                if matches!(name, "silent" | "enabled") {
                    for phase in [0, 2] {
                        handle
                            .update(cx, |_, w, _| {
                                crate::mac::strength_pointer(
                                    w,
                                    phase,
                                    gpui::point(px(204.), px(204.)),
                                )
                            })
                            .unwrap();
                        cx.background_executor()
                            .timer(Duration::from_millis(75))
                            .await;
                    }
                }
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
            for line in include_str!("../reference/interaction/forms.points").lines() {
                let (x, y) = line.split_once(' ').unwrap();
                let position = gpui::point(px(x.parse().unwrap()), px(y.parse().unwrap()));
                for phase in [0, 2] {
                    handle
                        .update(cx, |_, w, _| {
                            crate::mac::strength_pointer(w, phase, position)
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
