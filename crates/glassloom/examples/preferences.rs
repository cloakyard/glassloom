//! Responsive settings. N narrows, R mirrors, L enlarges text, M changes material, G shows the layout study. Press 1 to 4 to focus a control.
#[path = "preferences/scene.rs"]
mod scene;
use glassloom::gpui::Application;

fn main() {
    let app = Application::with_platform(glassloom::gpui_platform::current_platform(false));
    app.run(|cx| scene::install(cx, |_| {}));
}
