//! An action menu shared by the Metal and Linux wgpu previews.
use glassloom::{
    GlassMenu,
    gpui::{
        App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, div,
        prelude::*, px, rgb, size,
    },
};

struct Example {
    selection: &'static str,
    actions: u32,
}

impl Render for Example {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let view = cx.weak_entity();
        let choose = |name: &'static str| {
            let view = view.clone();
            move |_: &mut Window, cx: &mut App| {
                let _ = view.update(cx, |view, cx| {
                    view.selection = name;
                    view.actions += 1;
                    cx.notify();
                });
            }
        };
        let text = format!("{} / {}", self.selection, self.actions);
        if std::env::var_os("GLASS_TRACE_FIXTURE").is_some() {
            println!("menu state {text}");
        }
        let status = div().id("result").child(text.clone());
        #[cfg(gpui_accesskit)]
        let status = status.role(glassloom::gpui::Role::Label).aria_value(text);
        div()
            .size_full()
            .flex()
            .flex_col()
            .items_center()
            .pt(px(78.))
            .gap(px(150.))
            .bg(rgb(0x388fa3))
            .child(
                GlassMenu::new("layers", "Layers")
                    .item("Depth contours", choose("Depth contours"))
                    .disabled_item("Currents")
                    .item("Soundings", choose("Soundings"))
                    .separator()
                    .item("Reset view", choose("Reset view")),
            )
            .child(status)
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(360.), px(340.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass menu");
                cx.new(|_| Example {
                    selection: "None",
                    actions: 0,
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
