//! Replay the shared shape example inside an active, appearance-scoped GPUI window.
#[path = "../crates/glassloom/examples/shapes/scene.rs"]
mod scene;
use gpui::{
    App, Application, Bounds, Context, FocusHandle, KeyDownEvent, Render, Window, WindowBounds,
    WindowOptions, prelude::*, px, size,
};
use std::{path::PathBuf, time::Duration};

struct Example {
    step: usize,
    motion_focus: Option<FocusHandle>,
    fractional: bool,
}
unsafe extern "C" {
    fn probe_start_shape_motion(
        view: *mut std::ffi::c_void,
        path: *const std::ffi::c_char,
        fractional: bool,
    );
}

impl Render for Example {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        if let Some(focus) = &self.motion_focus {
            let board = if self.fractional {
                scene::fractional(self.step, 0, false)
            } else {
                scene::motion(self.step)
            };
            board.track_focus(focus).on_key_down(cx.listener(
                |view, event: &KeyDownEvent, _, cx| {
                    if view.fractional {
                        if event.keystroke.key == "right" && !event.is_held {
                            view.step = (view.step + 1) % scene::FRACTIONAL_STATES;
                            cx.notify();
                        }
                    } else if let Ok(step @ 0..=4) = event.keystroke.key.parse::<usize>() {
                        view.step = step;
                        cx.notify();
                    }
                },
            ))
        } else {
            scene::study(w, self.step)
        }
    }
}

pub fn run(dir: PathBuf, dark: bool, flag: &str) {
    let motion = flag != "--capture-shapes";
    let double_buffered = flag == "--capture-shape-motion-double";
    let fractional = flag == "--capture-shape-fractional";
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
                    cx.new(|cx| {
                        if double_buffered {
                            assert!(glassloom::GlassBuffering::Double.apply(w));
                        }
                        let motion_focus = motion.then(|| {
                            let focus = cx.focus_handle();
                            w.focus(&focus);
                            focus
                        });
                        Example {
                            step: 0,
                            motion_focus,
                            fractional,
                        }
                    })
                },
            )
            .unwrap();
        cx.activate(true);
        if motion {
            let path = std::ffi::CString::new(dir.as_os_str().as_encoded_bytes()).unwrap();
            handle
                .update(cx, |_, w, _| unsafe {
                    probe_start_shape_motion(crate::mac::host(w), path.as_ptr(), fractional);
                })
                .unwrap();
            return;
        }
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
                        view.step = state;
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
