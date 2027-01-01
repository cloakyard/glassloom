//! Open independent library windows, filter the list and navigate the results.
//! On Linux, pass --x11 to compare the same scene through X11 or XWayland.
#[path = "library/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    #[cfg(all(gpui_accesskit, not(target_os = "linux")))]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(all(gpui_accesskit, target_os = "linux"))]
    let app = {
        let platform = if std::env::args_os().skip(1).any(|arg| arg == "--x11") {
            if std::env::var_os("DISPLAY").is_none_or(|display| display.is_empty()) {
                eprintln!("--x11 requires an X11 or XWayland display (DISPLAY).");
                std::process::exit(2);
            }
            gpui_linux::linux_platform(glassloom::gpui::WindowingModes::X11)
        } else {
            gpui_linux::current_platform(false)
        };
        Application::with_platform(platform)
    };
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx| {
        scene::open_library(cx, |_| {});
        cx.activate(true);
    });
}
