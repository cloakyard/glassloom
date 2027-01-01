//! A consuming app that imports GPUI through the glass crate.
use glassloom::{
    GlassMaterial, GlassSurface,
    gpui::{
        App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, div,
        prelude::*, px, rgb, size,
    },
};

struct Example;

impl Render for Example {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let backdrop = rgb(0x72bab1);
        let (surface, foreground) = GlassSurface::new(GlassMaterial::Clear, px(38.))
            .with_foreground_over(backdrop, window, cx);
        div()
            .relative()
            .size_full()
            .bg(backdrop)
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
                    .child(surface)
                    .child(div().text_color(foreground).child("Soundings")),
            )
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app: Application = gpui_linux::application();
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(370.), px(180.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |w, cx| {
                w.set_window_title("Glassloom Surface");
                if std::env::var_os("GLASSLOOM_REPORT_GPU").is_some() {
                    eprintln!("GPUI adapter: {:?}", w.gpu_specs());
                }
                cx.new(|_| Example)
            },
        );
        #[cfg(gpui_accesskit)]
        opened.detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        opened.unwrap();
        cx.activate(true);
    });
}
