//! Animate a mesh sky over two asynchronously generated landscapes.
//! Press X to unload the image. Pass --elastic to refresh on crossing the
//! pull threshold and see the landscape spring back after lift.
#[path = "daybreak/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx| scene::install(cx, |_| {}));
}
