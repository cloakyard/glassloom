//! Two single-line editors with selection, keyboard traversal and submission.
#[path = "fields/scene.rs"]
mod scene;
use glassloom::gpui::{
    App, Application, Bounds, WindowBounds, WindowOptions, prelude::*, px, size,
};

fn main() {
    let app = Application::with_platform(glassloom::gpui_platform::current_platform(false));
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(416.), px(206.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass fields");
                cx.new(|cx| {
                    scene::Example::new(
                        window,
                        cx,
                        std::env::args().any(|a| a == "--study")
                            && std::env::var_os("GLASS_TRACE_FIXTURE").is_some(),
                    )
                })
            },
        );
        opened.detach_and_log_err(cx);
        cx.activate(true);
    });
}
