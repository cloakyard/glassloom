//! Open independent library windows, filter the list and navigate the results.
#[path = "library/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx| {
        scene::open_library(cx, |_| {});
        cx.activate(true);
    });
}
