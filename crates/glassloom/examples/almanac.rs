//! Plan one arrival and a set of session dates on a shared glass backdrop.
//! Pass `--touch` to try the 44 pt Calendar help button in the same toolbar.
#[path = "almanac/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    let app = Application::with_platform(glassloom::gpui_platform::current_platform(false));
    app.run(|cx| {
        if std::env::args_os().any(|arg| arg == "--touch") {
            glassloom::GlassControlPresentation::Touch.apply(cx);
        }
        scene::install(cx, |_| {});
    });
}
