//! One large, solid button per strength, with an AT-SPI readable action counter.
use glassloom::{
    GlassButton, GlassButtonSize,
    gpui::{
        App, Application, Bounds, Context, Role, Window, WindowBounds, WindowOptions, div,
        prelude::*, px, rgb, size,
    },
};

struct Buttons(u32);

impl Render for Buttons {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let status = format!("Actions {}", self.0);
        let mut root = div().relative().size_full().bg(rgb(0x388fa3)).child(
            div()
                .id("status")
                .role(Role::Label)
                .aria_value(status.clone())
                .text_size(px(10.))
                .child(status),
        );
        for (i, percent) in [0, 10, 15, 50, 100].into_iter().enumerate() {
            let view = cx.weak_entity();
            let button = GlassButton::new(("opaque", i), "Soundings", move |_, cx| {
                let _ = view.update(cx, |v, cx| {
                    v.0 += 1 << i;
                    cx.notify();
                });
            })
            .control_size(GlassButtonSize::Large)
            .opaque(true)
            .strength(percent as f32 / 100.);
            root = root.child(
                div()
                    .absolute()
                    .left(px(0.))
                    .top(px((9 + i * 62) as f32))
                    .w_full()
                    .h(px(62.))
                    .flex()
                    .items_center()
                    .justify_center()
                    .child(button),
            );
        }
        root
    }
}

fn main() {
    Application::with_platform(gpui_linux::current_platform(false)).run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(360.), px(340.)), cx);
        cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass opaque buttons");
                cx.new(|_| Buttons(0))
            },
        )
        .detach_and_log_err(cx);
        cx.activate(true);
    });
}
