//! Select and edit text across a field, document and masked input.
#[path = "touch_edit/check.rs"]
mod check;
#[path = "touch_edit/scene.rs"]
mod scene;
use glassloom::gpui::*;

#[cfg(target_os = "windows")]
#[path = "ranges/dpi.rs"]
mod dpi;
#[cfg(target_os = "windows")]
#[path = "touch_edit/ime.rs"]
mod ime;
const WIDTH: i32 = 396;
const HEIGHT: i32 = 320;

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx| {
        let size = size(px(WIDTH as f32), px(HEIGHT as f32));
        let bounds = Bounds::centered(None, size, cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                window_min_size: Some(size),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Trail notes");
                let view = cx.new(|cx| {
                    scene::Notes::new(window, cx, std::env::args().any(|arg| arg == "--study"))
                });
                if std::env::args().any(|arg| arg == "--mixed") {
                    let title = view.read(cx).title.clone();
                    title.update(cx, |field, cx| field.set_text("A אבג B", cx));
                    let note = view.read(cx).note.clone();
                    note.update(cx, |field, cx| {
                        // A direction change, a hard break, a soft wrap and a
                        // combining sequence in the same accessibility tree.
                        field.set_text(
                            &format!(
                                "A אבג B\n{}end\ne\u{301}cho\nNorth\nSouth",
                                "Wind ".repeat(15)
                            ),
                            cx,
                        );
                        field.select_utf16(0..0, cx);
                    });
                }
                if std::env::args().any(|arg| arg == "--check-text") {
                    check::start(view.clone(), window, cx);
                }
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
