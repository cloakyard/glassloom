//! Click or hold either arrow, use Tab and the arrow keys, or set the value through accessibility.
use glassloom::{
    GlassStepper,
    gpui::{
        App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, div,
        prelude::*, px, rgb, size,
    },
};

struct Example {
    value: f64,
    root: glassloom::gpui::FocusHandle,
}

impl Render for Example {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let view = cx.weak_entity();
        div()
            .track_focus(&self.root)
            .on_key_down(glassloom::GlassButton::handle_tab)
            .size_full()
            .flex()
            .items_center()
            .justify_center()
            .bg(rgb(0x388fa3))
            .relative()
            .child(
                div()
                    .absolute()
                    .top(px(44.))
                    .text_color(rgb(0xffffff))
                    .child(format!("Quantity   {:.0}", self.value)),
            )
            .child(
                GlassStepper::new(
                    "quantity",
                    "Quantity",
                    0.0..=20.0,
                    self.value,
                    move |value, _, cx| {
                        let _ = view.update(cx, |view, cx| {
                            view.value = value;
                            cx.notify();
                        });
                    },
                )
                .step(2.),
            )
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
                window.set_window_title("Glass stepper");
                let root = cx.focus_handle().tab_stop(false);
                window.focus(&root, cx);
                cx.new(|_| Example { value: 10., root })
            },
        );
        opened.detach_and_log_err(cx);
        cx.activate(true);
    });
}
