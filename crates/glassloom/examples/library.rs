//! Open independent library windows, filter the list and navigate the results.
//! On Linux, pass --x11 to compare the same scene through X11 or XWayland.
#[path = "library/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    #[cfg(not(target_os = "linux"))]
    let app: Application = glassloom::gpui_platform::application();
    #[cfg(target_os = "linux")]
    let app: Application = if std::env::args_os().skip(1).any(|arg| arg == "--x11") {
        if std::env::var_os("DISPLAY").is_none_or(|display| display.is_empty()) {
            eprintln!("--x11 requires an X11 or XWayland display (DISPLAY).");
            std::process::exit(2);
        }
        glassloom::gpui_platform::linux(glassloom::gpui::WindowingModes::X11)
    } else {
        glassloom::gpui_platform::application()
    };
    app.run(|cx| {
        scene::open_library(cx, |_| {});
        cx.activate(true);
    });
}
