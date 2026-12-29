//! Plan one arrival and a set of session dates on a shared glass backdrop.
//! Pass `--touch` to try the 44 pt Calendar help button in the same toolbar.
#[path = "almanac/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx| {
        if std::env::args_os().any(|arg| arg == "--touch") {
            glassloom::GlassControlPresentation::Touch.apply(cx);
        }
        scene::install(cx, |_| {});
    });
}
