//! Responsive settings. N narrows, R mirrors, L enlarges text, M changes material, G shows the layout study. Press 1 to 4 to focus a control.
#[path = "preferences/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx| scene::install(cx, |_| {}));
}
