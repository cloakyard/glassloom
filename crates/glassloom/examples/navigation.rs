//! Open an album, save and restore its path, then switch folders.
#[path = "navigation/scene.rs"]
mod scene;
use glassloom::gpui::{
    App, Application, Bounds, WindowBounds, WindowOptions, prelude::*, px, size,
};

fn main() {
    let app = Application::with_platform(glassloom::gpui_platform::current_platform(false));
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(620.), px(400.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass navigation");
                cx.new(|_| {
                    let view = scene::Example::default();
                    println!("navigation initial {}", view.status());
                    view
                })
            },
        );
        opened.detach_and_log_err(cx);
        cx.activate(true);
    });
}
