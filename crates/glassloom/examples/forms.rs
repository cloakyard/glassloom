//! A working preferences form. Pass --study and press C for the geometry comparisons.
#[path = "forms/scene.rs"]
mod scene;
use glassloom::gpui::{
    App, Application, Bounds, Context, FocusHandle, KeyDownEvent, Render, Window, WindowBounds,
    WindowOptions, prelude::*, px, size,
};

struct Example {
    root: FocusHandle,
    state: usize,
    sounds: bool,
}
impl Render for Example {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let owner = cx.weak_entity();
        scene::panel(w, self.state, self.sounds, move |checked, _, cx| {
            let _ = owner.update(cx, |view, cx| {
                view.sounds = checked;
                println!("form hit sounds-{checked}");
                cx.notify();
            });
        })
        .track_focus(&self.root)
        .on_key_down(glassloom::GlassButton::handle_tab)
        .on_key_down(cx.listener(|view, event: &KeyDownEvent, _, cx| {
            if event.keystroke.key == "c" && !event.is_held {
                view.state = (view.state + 1) % 4;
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
        let bounds = Bounds::centered(None, size(px(520.), px(352.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass forms");
                let root = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                window.focus(&root, cx);
                #[cfg(not(gpui_accesskit))]
                window.focus(&root);
                cx.new(|_| Example {
                    state: if std::env::args().any(|a| a == "--study") {
                        0
                    } else {
                        3
                    },
                    root,
                    sounds: true,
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
