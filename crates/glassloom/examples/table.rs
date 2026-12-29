//! Sort columns, drag separators, and navigate a hierarchical table with arrow keys.
#[path = "table/scene.rs"]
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
        let height = 328.;
        let bounds = Bounds::centered(None, size(px(560.), px(height)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass table");
                cx.new(|_| {
                    let study = std::env::args().any(|arg| arg == "--study");
                    let app = scene::Library::new(study);
                    if study && std::env::args().any(|arg| arg == "--manual-pair") {
                        app.manual_pair()
                    } else {
                        app
                    }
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
