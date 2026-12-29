//! Filter places by name, choose a scope or submit a suggestion.
//! --water starts with custom swatches and host scope commands F2 through F4.
//! --recovery labels.json width [--large] opens a localized action and search.
#[path = "search/study.rs"]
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
        let args: Vec<_> = std::env::args().skip(1).collect();
        let mode = args.first().map(String::as_str);
        let water = mode == Some("--water");
        let recovery = mode == Some("--recovery");
        let large = args.iter().any(|arg| arg == "--large");
        let viewport = if recovery {
            let width: f32 = args[2].parse().expect("expected a numeric recovery width");
            size(px(width), px(if large { 142. } else { 376. }))
        } else {
            size(px(600.), px(448.))
        };
        let options = WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, viewport, cx))),
            ..Default::default()
        };
        if recovery {
            let text = serde_json::from_slice(&std::fs::read(&args[1]).expect("read labels"))
                .expect("expected a JSON array of title, description and action");
            let opened = cx.open_window(options, move |window, cx| {
                window.set_window_title("Glass recovery");
                cx.new(|cx| scene::Recovery::new(text, large, window, cx))
            });
            #[cfg(gpui_accesskit)]
            opened.detach_and_log_err(cx);
            #[cfg(not(gpui_accesskit))]
            opened.unwrap();
        } else {
            let opened = cx.open_window(options, move |window, cx| {
                window.set_window_title("Glass search");
                cx.new(|cx| {
                    if water {
                        scene::water(window, cx)
                    } else {
                        scene::Example::new(window, cx)
                    }
                })
            });
            #[cfg(gpui_accesskit)]
            opened.detach_and_log_err(cx);
            #[cfg(not(gpui_accesskit))]
            opened.unwrap();
        }
        cx.activate(true);
    });
}
