//! Resize the window and try the same commands inline and in More.
#[path = "adaptive_toolbar/overflow.rs"]
mod overflow;
#[path = "adaptive_toolbar/scene.rs"]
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
        let mut args = std::env::args().skip(1);
        if args.next().as_deref() == Some("--overflow-study") {
            let options = args.collect::<Vec<_>>();
            let bounds = Bounds::centered(None, size(px(640.), px(280.)), cx);
            let opened = cx.open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                move |w, cx| {
                    w.set_window_title("Toolbar overflow");
                    cx.new(|cx| overflow::Scene::guest(&options, w, cx))
                },
            );
            #[cfg(gpui_accesskit)]
            opened.detach_and_log_err(cx);
            #[cfg(not(gpui_accesskit))]
            opened.unwrap();
            cx.activate(true);
            return;
        }
        let bidi = std::env::args().any(|arg| arg == "--bidi-study");
        let captions = std::env::args().any(|arg| arg == "--caption-study");
        let search = std::env::args().any(|arg| arg == "--search-study");
        // The final suggestions initially fall below the viewport.
        let height = if search { 240. } else { 280. };
        let bounds = Bounds::centered(
            None,
            size(px(if captions || bidi { 360. } else { 640. }), px(height)),
            cx,
        );
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            move |window, cx| {
                window.set_window_title("Adaptive toolbar");
                cx.new(|cx| {
                    if search {
                        scene::Places::search_study(window, cx)
                    } else if bidi {
                        scene::Places::bidi_study(window, cx)
                    } else if captions {
                        scene::Places::caption_study(window, cx)
                    } else if std::env::args().any(|arg| arg == "--direction-study") {
                        scene::Places::direction_study(window, cx)
                    } else if std::env::args().any(|arg| arg == "--edge-study") {
                        scene::Places::resize_study(window, cx, true)
                    } else if std::env::args().any(|arg| arg == "--resize-study") {
                        scene::Places::resize_study(window, cx, false)
                    } else if std::env::args().any(|arg| arg == "--focus-study") {
                        scene::Places::focus_study(window, cx)
                    } else {
                        scene::Places::new(cx, std::env::args().any(|arg| arg == "--study"))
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
