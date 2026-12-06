//! Click minus or plus to vary the gap. Pass --three to include a center reset button.
#[path = "toolbar/pair.rs"]
mod pair;
use gpui_liquidglass::GlassPairMotion;
use gpui_liquidglass::gpui::{
    App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, div,
    prelude::*, px, rgb, size,
};

struct Toolbar {
    motion: GlassPairMotion,
    with_reset: bool,
}
impl Render for Toolbar {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let view = cx.weak_entity();
        div()
            .size_full()
            .flex()
            .items_center()
            .justify_center()
            .bg(rgb(0x388fa3))
            .child(pair::toolbar_row(
                44.,
                self.motion.gap(window, cx).into(),
                32.,
                self.with_reset,
                move |index, _, cx| {
                    let _ = view.update(cx, |view, cx| {
                        let target = f32::from(view.motion.target());
                        let gap = match index {
                            0 => target - 4.,
                            1 if view.with_reset => 8.,
                            _ => target + 4.,
                        };
                        view.motion.set_target(px(gap.clamp(0., 48.)));
                        cx.notify();
                    });
                },
            ))
    }
}
fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(320.), px(200.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass toolbar");
                cx.new(|_| Toolbar {
                    motion: GlassPairMotion::new(px(8.)),
                    with_reset: std::env::args().any(|arg| arg == "--three"),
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
