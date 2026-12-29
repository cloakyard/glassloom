//! Share native Mac menus, glass menus and shortcuts in a small note editor.
// With --command-study only, record committed state alongside native input.
mod scene {
    include!("notebook/scene.rs");

    pub fn record(notebook: Entity<Notebook>, cx: &mut App) {
        let note = notebook.read(cx);
        let state = serde_json::json!({
            "pinned": note.pinned, "sidebar": note.sidebar,
            "archive": note.archive, "snapshot": note.snapshot, "text": note.note(cx),
        });
        println!("notebook state {state}");
    }
}
use glassloom::gpui::{
    App, Application, Bounds, WindowBounds, WindowOptions, prelude::*, px, size,
};

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        scene::install(cx);
        let desk = std::env::args().nth(1).as_deref() == Some("--desk-study");
        let extent = if desk {
            size(
                px(std::env::args().nth(2).unwrap().parse().unwrap()),
                px(530.),
            )
        } else {
            size(px(800.), px(460.))
        };
        let bounds = Bounds::centered(None, extent, cx);
        let study = std::env::args().nth(1).as_deref() == Some("--command-study");
        let mut options = WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(bounds)),
            window_min_size: Some(size(px(600.), px(420.))),
            ..Default::default()
        };
        if study || desk {
            options.titlebar = None;
        }
        let opened = cx.open_window(options, move |w, cx| {
            w.set_window_title("Field Notes");
            let notebook = cx.new(|cx| scene::Notebook::new(w, cx));
            if study {
                scene::record(notebook.clone(), cx);
                cx.observe(&notebook, scene::record).detach();
            }
            notebook
        });
        #[cfg(gpui_accesskit)]
        opened.detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        opened.unwrap();
        cx.activate(true);
    });
}
