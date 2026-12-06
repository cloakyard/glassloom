//! Tab through two labels at each of the five desktop button sizes.
#[path = "button/grid.rs"]
mod grid;
use gpui_liquidglass::gpui::{
    App, Application, Bounds, WindowBounds, WindowOptions, prelude::*, px, size,
};

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(360.), px(340.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass button sizes");
                let view = cx.new(grid::ButtonGrid::new);
                #[cfg(gpui_accesskit)]
                window.focus(&view.read(cx).stops[0].clone(), cx);
                #[cfg(not(gpui_accesskit))]
                window.focus(&view.read(cx).stops[0]);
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
