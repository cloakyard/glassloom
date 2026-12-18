//! Select a folder, expand its children and edit the favorites without losing selection.
#[path = "sidebar/scene.rs"]
mod scene;
use glassloom::gpui::{
    App, Application, Bounds, WindowBounds, WindowOptions, prelude::*, px, size,
};

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let height = std::env::args()
            .find_map(|arg| arg.strip_prefix("--height=")?.parse::<u16>().ok())
            .map(f32::from)
            .unwrap_or(352.);
        let bounds = Bounds::centered(None, size(px(520.), px(height)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass sidebar");
                cx.new(|cx| {
                    scene::Library::new(std::env::args().any(|arg| arg == "--study"), window, cx)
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
