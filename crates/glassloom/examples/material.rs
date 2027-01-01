//! Standard material chart. A follows the system appearance or pins its current value.
//! B hides surfaces, S moves the backdrop, D switches appearance, O requests solid fills and H increases contrast. C, T, P and U isolate chroma, tint, brightness and blur. R resets the profile.
#[path = "material/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    let app = Application::with_platform(glassloom::gpui_platform::current_platform(false));
    app.run(|cx| scene::install(cx, |_| {}));
}
