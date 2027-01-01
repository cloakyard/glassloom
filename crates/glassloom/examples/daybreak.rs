//! Animate a mesh sky over two asynchronously generated landscapes.
//! Press X to unload the image. Pass --elastic to refresh on crossing the
//! pull threshold and see the landscape spring back after lift.
#[path = "daybreak/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    let app = Application::with_platform(glassloom::gpui_platform::current_platform(false));
    app.run(|cx| scene::install(cx, |_| {}));
}
