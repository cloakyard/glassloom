//! A writing desk, independent document editors, a utility panel and an app alert.
#[path = "studio/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    let app = Application::with_platform(glassloom::gpui_platform::current_platform(false));
    app.run(|cx| scene::install(cx, |_| {}));
}
