//! Press C to rotate the frames, show borders and compare corners over a moving backdrop.
//! In --fractional, press C to move the three compact lenses by quarter points.
//! Use --horizontal-split to turn the backdrop boundary through the lens center.
//! Append --first-y or --first-xy to rotate the three paths across the same backdrops.
//! Click the upper six contours to print the target in the terminal.
//! In --motion, use the arrow keys to reverse at any backdrop position.
#[path = "shapes/inherited.rs"]
mod inherited;
#[path = "shapes/masks.rs"]
mod masks;
#[path = "shapes/scene.rs"]
mod scene;
use glassloom::gpui::{
    App, Application, Bounds, Context, FocusHandle, KeyDownEvent, Render, Window, WindowBounds,
    WindowOptions, prelude::*, px, size,
};

struct Example {
    root: FocusHandle,
    state: usize,
    motion: bool,
    fractional: bool,
    first_axis: usize,
    horizontal_split: bool,
    strokes: bool,
}
impl Render for Example {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let board = if self.fractional {
            scene::fractional(self.state, self.first_axis, self.horizontal_split)
        } else if self.strokes {
            scene::tiles(2, self.state == 1)
        } else if self.motion {
            scene::motion(self.state)
        } else {
            scene::study(w, self.state)
        };
        board.track_focus(&self.root).on_key_down(cx.listener(
            |view, event: &KeyDownEvent, _, cx| {
                if event.is_held {
                    return;
                }
                let count = if view.fractional {
                    scene::FRACTIONAL_STATES
                } else if view.strokes {
                    2
                } else if view.motion {
                    scene::SHIFTS.len() - 1 // Last sample repeats the first.
                } else {
                    scene::STATES
                };
                let next = match event.keystroke.key.as_str() {
                    "c" => (view.state + 1) % count,
                    "left" if view.motion => view.state.saturating_sub(1),
                    "right" if view.motion => (view.state + 1).min(count - 1),
                    _ => return,
                };
                if next != view.state {
                    view.state = next;
                    cx.notify();
                }
            },
        ))
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        if std::env::args().any(|arg| arg == "--inherited-study") {
            return inherited::install(cx);
        }
        if std::env::args().any(|arg| arg == "--shapes-study") {
            return masks::install(cx);
        }
        let bounds = Bounds::centered(None, size(px(520.), px(352.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass shapes");
                let root = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                window.focus(&root, cx);
                #[cfg(not(gpui_accesskit))]
                window.focus(&root);
                cx.new(|_| Example {
                    state: 0,
                    root,
                    strokes: std::env::args().any(|arg| arg == "--stroke-study"),
                    horizontal_split: std::env::args().any(|arg| arg == "--horizontal-split"),
                    first_axis: if std::env::args().any(|arg| arg == "--first-y") {
                        1
                    } else if std::env::args().any(|arg| arg == "--first-xy") {
                        2
                    } else {
                        0
                    },
                    fractional: std::env::args().any(|arg| arg == "--fractional"),
                    motion: std::env::args().any(|arg| arg == "--motion"),
                })
            },
        );
        #[cfg(gpui_accesskit)]
        opened.detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        opened.unwrap();
        cx.activate(true);
    });
}
