//! Capture with a sample device. Escape cancels a pending import.
//! Run with --verify-imports to exercise the providers without a window.
//! D cycles devices, V changes presentation, L changes toolbar layout.
mod scene {
    include!("lightbox/scene.rs");
    pub mod verify {
        include!("lightbox/verify.rs");
    }
}
use glassloom::gpui::Application;

fn main() {
    let verify = std::env::args_os().any(|arg| arg == "--verify-imports");
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(verify));
    #[cfg(not(gpui_accesskit))]
    let app = if verify {
        Application::headless()
    } else {
        Application::new()
    };
    if verify {
        return app.run(scene::verify::run);
    }
    app.run(|cx| {
        scene::install(
            cx,
            |_| {},
            std::env::var_os("GLASS_LIGHTBOX_REPORT").map(Into::into),
        )
    });
}
