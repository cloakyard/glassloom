//! A confirmation nested inside a review sheet.
#[path = "sheet/nested.rs"]
mod nested;
use glassloom::gpui::{
    App, Application, Bounds, WindowBounds, WindowOptions, prelude::*, px, size,
};

fn main() {
    let app = Application::with_platform(glassloom::gpui_platform::current_platform(false));
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(360.), px(340.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass sheet");
                let view = cx.new(nested::NestedSheet::new);
                window.focus(&view.read(cx).opener.clone(), cx);
                view
            },
        );
        opened.detach_and_log_err(cx);
        cx.activate(true);
    });
}
