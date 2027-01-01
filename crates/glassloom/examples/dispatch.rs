//! A field journal inbox with gesture and keyboard actions and nested presentations.
#[path = "dispatch/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    let app = Application::with_platform(glassloom::gpui_platform::current_platform(false));
    app.run(|cx| scene::install(cx, |_| {}));
}
