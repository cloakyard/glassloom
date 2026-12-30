//! Standard material chart. A follows the system appearance or pins its current value.
//! B hides surfaces, S moves the backdrop, D switches appearance, O requests solid fills and H increases contrast. C, T, P and U isolate chroma, tint, brightness and blur. R resets the profile.
#[path = "material/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx| scene::install(cx, |_| {}));
}
