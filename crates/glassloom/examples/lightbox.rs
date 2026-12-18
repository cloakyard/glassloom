//! Capture with a sample device. D cycles devices, V changes presentation, L changes toolbar layout.
#[path = "lightbox/scene.rs"]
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
            std::env::var_os("GLASS_LIGHTBOX_REPORT").map(Into::into),
        )
    });
}
