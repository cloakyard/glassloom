//! Choose a station and a recording. Compare touch spacing with desktop rows.
#[path = "rows/scene.rs"]
mod scene;
use glassloom::gpui::*;

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx| {
        let size = size(px(596.), px(346.));
        let bounds = Bounds::centered(None, size, cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                window_min_size: Some(size),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Field recordings");
                cx.new(|_| scene::Recordings::new(std::env::args().any(|arg| arg == "--study")))
            },
        );
        #[cfg(gpui_accesskit)]
        opened.detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        opened.unwrap();
        cx.activate(true);
    });
}
