//! Pass --links for a locally intercepted link and the three label layouts.
//! Add --guide to show the link as a Help button and --touch for its larger layout.
//! On macOS, --links --help-book BOOK_ID uses a packaged Help Book.
//! Pass --variants for bordered, plain, destructive and default actions.
//! Pass --prominent for the accented action style.
//! Tab through two labels at each of the five desktop button sizes.
#[path = "button/grid.rs"]
mod grid;
use glassloom::gpui::{
    App, Application, Bounds, WindowBounds, WindowOptions, prelude::*, px, size,
};

fn main() {
    let app = Application::with_platform(glassloom::gpui_platform::current_platform(false));
    app.run(|cx: &mut App| {
        if std::env::args_os().any(|arg| arg == "--touch") {
            glassloom::GlassControlPresentation::Touch.apply(cx);
        }
        let bounds = Bounds::centered(None, size(px(360.), px(340.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass button sizes");
                let view = cx.new(grid::ButtonGrid::new);
                view.update(cx, |grid, cx| grid.initial_focus(window, cx));
                view
            },
        );
        opened.detach_and_log_err(cx);
        cx.activate(true);
    });
}
