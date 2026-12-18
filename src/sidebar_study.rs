//! Replay the shared layout example inside an active, appearance-scoped GPUI window.
#[path = "../crates/glassloom/examples/sidebar/scene.rs"]
pub(super) mod scene;
use gpui::{
    App, Application, Bounds, Keystroke, WindowBounds, WindowOptions, prelude::*, px, size,
};
use std::{path::PathBuf, time::Duration};

pub fn run(dir: PathBuf, dark: bool, access: bool) {
    if access {
        std::fs::write(dir.join("outline.jsonl"), []).unwrap();
    }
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
                    cx.new(|cx| scene::Library::new(true, w, cx))
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| {
            cx.background_executor()
                .timer(Duration::from_millis(500))
                .await;
            for line in include_str!("../reference/interaction/sidebar.steps").lines() {
                let parts: Vec<_> = line.split(':').collect();
                let name = parts[0];
                let action = access
                    .then(|| crate::outline_study::sidebar(name))
                    .flatten();
                if let Some((request, label)) = action {
                    handle
                        .update(cx, |_, w, _| request.invoke(w, label))
                        .unwrap();
                } else {
                    match &parts[..] {
                        [_] => {}
                        [_, key] => {
                            gpui::AnyWindowHandle::from(handle)
                                .update(cx, |_, w, app| {
                                    w.dispatch_keystroke(Keystroke::parse(key).unwrap(), app);
                                })
                                .unwrap();
                        }
                        [_, x, y] => {
                            let pos = gpui::point(px(x.parse().unwrap()), px(y.parse().unwrap()));
                            for phase in [0, 2] {
                                handle
                                    .update(cx, |_, w, _| {
                                        crate::mac::strength_pointer(w, phase, pos)
                                    })
                                    .unwrap();
                                cx.background_executor()
                                    .timer(Duration::from_millis(70))
                                    .await;
                            }
                        }
                        _ => panic!("unexpected sidebar step"),
                    }
                }
                cx.background_executor()
                    .timer(Duration::from_millis(240))
                    .await;
                let capture = handle
                    .update(cx, |_, w, _| {
                        if access {
                            crate::outline_study::record(w, &dir, name, action);
                        }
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
