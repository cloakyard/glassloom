//! Open Details to adjust the shared glass. Press 0 to restore its original width.
//! Set GLASSLOOM_PANES_DIR to an existing app directory to remember the width.
#[path = "scroll_bars/edge_profile.rs"]
mod edge_profile;
#[path = "support/pane_file.rs"]
mod pane_file;
#[path = "scroll_bars/scene.rs"]
mod scene;
use glassloom::gpui::{
    App, Application, Bounds, WindowBounds, WindowOptions, prelude::*, px, size,
};

#[derive(serde::Deserialize, serde::Serialize)]
#[serde(deny_unknown_fields)]
struct Width {
    version: u8,
    width: f32,
}

impl pane_file::Layout for Width {
    const DIRECTORY: &'static str = "GLASSLOOM_PANES_DIR";
    const FILE: &'static str = "inspector-layout.json";
    fn valid(&self) -> bool {
        self.version == 1 && (scene::MIN_WIDTH..=scene::MAX_WIDTH).contains(&self.width)
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(720.), px(400.)), cx);
        if let Ok(mode) = std::env::var("GLASS_EDGE_PROFILE") {
            let opened = cx.open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                move |w, cx| {
                    w.set_window_title("Edge profile");
                    cx.new(|cx| edge_profile::Profile::new(mode == "rtl", w, cx))
                },
            );
            #[cfg(gpui_accesskit)]
            opened.detach_and_log_err(cx);
            #[cfg(not(gpui_accesskit))]
            opened.unwrap();
            cx.activate(true);
            return;
        }
        let study = std::env::args().any(|arg| arg == "--inspector-study");
        let opened = cx.open_window(
            WindowOptions {
                titlebar: if study {
                    None
                } else {
                    WindowOptions::default().titlebar
                },
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                window_min_size: Some(size(px(280.), px(340.))),
                ..Default::default()
            },
            move |w, cx| {
                w.set_window_title("Color samples");
                if study {
                    return cx.new(|cx| scene::Samples::study(w, cx));
                }
                let (store, initial) = pane_file::Store::<Width>::open(cx);
                cx.new(|cx| {
                    scene::Samples::new(w, cx, initial.map(|value| px(value.width)), move |size| {
                        store.save(Width {
                            version: 1,
                            width: size.into(),
                        });
                    })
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
