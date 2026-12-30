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
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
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
        #[cfg(gpui_accesskit)]
        opened.detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        opened.unwrap();
        cx.activate(true);
    });
}
