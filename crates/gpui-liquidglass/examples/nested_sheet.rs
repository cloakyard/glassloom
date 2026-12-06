//! A confirmation nested inside a review sheet.
#[path = "sheet/nested.rs"]
mod nested;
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
                window.set_window_title("Glass sheet");
                let view = cx.new(nested::NestedSheet::new);
                #[cfg(gpui_accesskit)]
                window.focus(&view.read(cx).opener.clone(), cx);
                #[cfg(not(gpui_accesskit))]
                window.focus(&view.read(cx).opener);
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
