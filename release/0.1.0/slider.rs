//! Drag, use the arrow keys or adjust the slider through accessibility.
use glassloom::{
    GlassSlider,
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
        slider_scene(&self.root, self.value, move |value, _, cx| {
            let _ = view.update(cx, |view, cx| {
                view.value = value;
                cx.notify();
            });
        })
    }
}

pub(crate) fn slider_scene(
    root: &glassloom::gpui::FocusHandle,
    value: f64,
    on_change: impl Fn(f64, &mut Window, &mut App) + 'static,
) -> glassloom::gpui::Div {
    div()
        .track_focus(root)
        .on_key_down(glassloom::GlassButton::handle_tab)
        .size_full()
        .flex()
        .items_center()
        .justify_center()
        .bg(rgb(0x388fa3))
        .child(
            div()
                .w(px(280.))
                .flex()
                .flex_col()
                .gap(px(12.))
                .text_color(rgb(0xffffff))
                .child(format!("Glass strength   {:.0}%", value))
                .child(
                    GlassSlider::new("strength", "Glass strength", 0.0..=100.0, value, on_change)
                        .step(5.)
                        .ticks(true)
                        .strength((value / 100.) as f32),
                )
                .child(
                    div()
                        .relative()
                        .h(px(44.))
                        .w_full()
                        .flex()
                        .items_center()
                        .justify_center()
                        .child(
                            div()
                                .absolute()
                                .left(px(58.))
                                .w(px(8.))
                                .h_full()
                                .bg(rgb(0xff9732)),
                        )
                        .child(glassloom::GlassSurface::at_strength(
                            (value / 100.) as f32,
                            px(22.),
                        ))
                        .child("Clear · Regular · Frosted"),
                ),
        )
}

fn main() {
    #[cfg(target_os = "linux")]
    let app = Application::with_platform(glassloom::gpui_linux::current_platform(false));
    #[cfg(not(target_os = "linux"))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(360.), px(200.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass slider");
                let root = cx.focus_handle().tab_stop(false);
                #[cfg(target_os = "linux")]
                window.focus(&root, cx);
                #[cfg(not(target_os = "linux"))]
                window.focus(&root);
                cx.new(|_| Example { value: 50., root })
            },
        );
        #[cfg(target_os = "linux")]
        opened.detach_and_log_err(cx);
        #[cfg(not(target_os = "linux"))]
        opened.unwrap();
        cx.activate(true);
    });
}
