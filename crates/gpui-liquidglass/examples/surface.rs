//! A consuming app that imports GPUI through the glass crate.
use gpui_liquidglass::{
    GlassMaterial, GlassSurface,
    gpui::{
        App, Application, Bounds, Context, Render, Window, WindowAppearance, WindowBounds,
        WindowOptions, div, prelude::*, px, rgb, size,
    },
};

struct Example;

impl Render for Example {
    fn render(&mut self, window: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let foreground = match window.appearance() {
            WindowAppearance::Dark | WindowAppearance::VibrantDark => 0xffffff,
            _ => 0x121820,
        };
        div()
            .relative()
            .size_full()
            .bg(rgb(0x72bab1))
            .child(
                div()
                    .absolute()
                    .left(px(130.))
                    .w(px(30.))
                    .h_full()
                    .bg(rgb(0xf6b98a)),
            )
            .child(
                div()
                    .absolute()
                    .left(px(65.))
                    .top(px(45.))
                    .w(px(220.))
                    .h(px(76.))
                    .flex()
                    .items_center()
                    .justify_center()
                    .child(GlassSurface::new(GlassMaterial::Clear, px(38.)))
                    .child(div().text_color(rgb(foreground)).child("Soundings")),
            )
    }
}

fn main() {
    Application::new().run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(370.), px(180.)), cx);
        cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |_, cx| cx.new(|_| Example),
        )
        .unwrap();
        cx.activate(true);
    });
}
