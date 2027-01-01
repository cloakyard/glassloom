//! Use touch-sized targets with compact desktop controls.
#[path = "touch_targets/scene.rs"]
mod scene;
use glassloom::gpui::*;

fn main() {
    let app = Application::with_platform(glassloom::gpui_platform::current_platform(false));
    app.run(|cx| {
        let size = size(px(404.), px(348.));
        let bounds = Bounds::centered(None, size, cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                window_min_size: Some(size),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Playback settings");
                cx.new(|_| scene::Playback::new(std::env::args().any(|arg| arg == "--study")))
            },
        );
        opened.detach_and_log_err(cx);
        cx.activate(true);
    });
}
