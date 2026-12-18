//! Choose a postcard, then review it before copying or sharing.
#[path = "postcard/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx| {
        scene::install(
            cx,
            |_| {},
            std::env::var_os("GLASS_POSTCARD_REPORT").map(Into::into),
        )
    });
}
