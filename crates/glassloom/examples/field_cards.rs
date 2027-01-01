//! Put the keyboard focus indicator on a translucent card around each input.
#[path = "field_cards/scene.rs"]
mod scene;

use glassloom::gpui::{App, Application, Bounds, WindowBounds, WindowOptions, prelude::*};

fn main() {
    let app = Application::with_platform(glassloom::gpui_platform::current_platform(false));
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, scene::size(), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Track details");
                cx.new(|cx| scene::Cards::new(window, cx))
            },
        );
        opened.detach_and_log_err(cx);
        cx.activate(true);
    });
}
