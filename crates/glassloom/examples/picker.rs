//! A host-owned selection shared by pointer, keyboard and assistive input.
use glassloom::{
    GlassSegmentedPicker,
    gpui::{
        App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, div,
        prelude::*, px, rgb, size,
    },
};

struct Example {
    selected: usize,
}

impl Render for Example {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let view = cx.weak_entity();
        div()
            .size_full()
            .flex()
            .items_center()
            .justify_center()
            .bg(rgb(0x388fa3))
            .child(GlassSegmentedPicker::new(
                "range",
                "Range",
                ["Near", "Mid", "Far"],
                self.selected,
                move |index, _, cx| {
                    let _ = view.update(cx, |view, cx| {
                        view.selected = index;
                        cx.notify();
                    });
                },
            ))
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
            |_, cx| cx.new(|_| Example { selected: 0 }),
        );
        opened.detach_and_log_err(cx);
        cx.activate(true);
    });
}
