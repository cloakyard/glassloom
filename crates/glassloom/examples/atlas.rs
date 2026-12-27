//! Group a coastal notebook and forecasts in a collapsible glass tab bar.
//! Pass `--touch-motion` or `--pointer-motion` to try the same tab response
//! with every input device. By default each press follows its device.
#[path = "atlas/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx| scene::install(cx, |_| {}));
}
