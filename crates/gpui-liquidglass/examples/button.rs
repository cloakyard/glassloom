//! The same consumer builds against the macOS and Linux preview manifests.
use gpui_liquidglass::{
    GlassButton,
    gpui::{
        App, Application, Bounds, Context, FocusHandle, Render, Window, WindowBounds,
        WindowOptions, div, prelude::*, px, rgb, size,
    },
};

struct Example {
    count: u32,
    focus: FocusHandle,
}

impl Render for Example {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let view = cx.weak_entity();
        let label = format!("Actions {}", self.count);
        let counter = div().id("action-count").child(label.clone());
        #[cfg(gpui_accesskit)]
        let counter = counter
            .role(gpui_liquidglass::gpui::Role::Label)
            .aria_label(label);
        div()
            .size_full()
            .flex()
            .flex_col()
            .items_center()
            .justify_center()
            .gap(px(12.))
            .bg(rgb(0x388fa3))
            .child(
                GlassButton::new("soundings", "Soundings", move |_, cx| {
                    let _ = view.update(cx, |view, cx| {
                        view.count += 1;
                        cx.notify();
                    });
                })
                .track_focus(&self.focus),
            )
            .child(counter)
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(360.), px(200.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                cx.new(|cx| {
                    let focus = cx.focus_handle();
                    #[cfg(gpui_accesskit)]
                    window.focus(&focus, cx);
                    #[cfg(not(gpui_accesskit))]
                    window.focus(&focus);
                    Example { count: 0, focus }
                })
            },
        );
        #[cfg(gpui_accesskit)]
        opened.detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        opened.unwrap();
        cx.activate(true);
    });
}
