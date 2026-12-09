//! Press C to cycle alignment, clipping, the live Regular capsule and restoration.
#[path = "images/scene.rs"]
mod scene;
use glassloom::gpui::{
    App, Application, Bounds, Context, FocusHandle, KeyDownEvent, Render, Window, WindowBounds,
    WindowOptions, prelude::*, px, size,
};
struct Example {
    root: FocusHandle,
    state: usize,
    art: scene::Artwork,
}

impl Render for Example {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        self.art
            .scene(w, self.state)
            .track_focus(&self.root)
            .on_key_down(cx.listener(|view, event: &KeyDownEvent, _, cx| {
                if event.keystroke.key == "c" && !event.is_held {
                    view.state = (view.state + 1) % scene::STATES.len();
                    cx.notify();
                }
            }))
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(560.), px(360.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass images");
                let root = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                window.focus(&root, cx);
                #[cfg(not(gpui_accesskit))]
                window.focus(&root);
                cx.new(|cx| Example {
                    state: 0,
                    root,
                    art: scene::Artwork::new(cx),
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
