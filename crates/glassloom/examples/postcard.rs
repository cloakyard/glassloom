//! Choose a postcard, then review it before copying or sharing.
#[path = "postcard/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    let app = Application::with_platform(glassloom::gpui_platform::current_platform(false));
    app.run(|cx| {
        scene::install(
            cx,
            |_| {},
            std::env::var_os("GLASS_POSTCARD_REPORT").map(Into::into),
        )
    });
}
