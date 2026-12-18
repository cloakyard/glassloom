//! Plan one arrival and a set of session dates on a shared glass backdrop.
#[path = "almanac/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx| scene::install(cx, |_| {}));
}
