//! Edit a live tint on two backgrounds or move an anchored popover.
// The window study logs the same state as the hidden Mac comparison.
mod scene {
    include!("palette/scene.rs");

    pub fn record(palette: &Palette) {
        let bytes = |v: Rgba| [v.r, v.g, v.b, v.a].map(|x| (x * 255.).round() as u8);
        let state = serde_json::json!({
            "preview": bytes(palette.preview), "selection": bytes(palette.tint.color()),
            "commits": palette.commits, "resets": palette.resets,
            "presented": palette.tint.is_presented(), "details": palette.details.is_presented(),
            "rgbOnly": palette.rgb_only,
        });
        println!("palette state {state}");
    }
}
use glassloom::gpui::{
    App, Application, Bounds, WindowBounds, WindowOptions, prelude::*, px, size,
};

fn main() {
    let app = Application::with_platform(glassloom::gpui_platform::current_platform(false));
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(760.), px(540.)), cx);
        let study = std::env::args().nth(1).as_deref() == Some("--palette-study");
        let mut options = WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(bounds)),
            window_min_size: Some(size(px(320.), px(300.))),
            ..Default::default()
        };
        if study {
            options.titlebar = None;
        }
        let opened = cx.open_window(options, move |w, cx| {
            w.set_window_title("Tint studio");
            cx.new(|cx| {
                let mut palette = scene::Palette::new(w, cx);
                if study {
                    palette.record = Some(scene::record);
                }
                palette
            })
        });
        opened.detach_and_log_err(cx);
        cx.activate(true);
    });
}
