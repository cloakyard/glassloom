//! The same consumer builds against the macOS and Linux preview manifests.
use glassloom::{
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
        let counter = counter.role(glassloom::gpui::Role::Label).aria_value(label);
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
    let app = Application::with_platform(glassloom::gpui_platform::current_platform(false));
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
                    GlassButton::focus_for_navigation(&focus, window, cx);
                    Example { count: 0, focus }
                })
            },
        );
        opened.detach_and_log_err(cx);
        cx.activate(true);
    });
}
