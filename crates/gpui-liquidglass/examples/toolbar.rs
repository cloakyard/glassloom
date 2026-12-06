//! Click either tool to vary the gap. Both can also be activated by keyboard or accessibility.
#[path = "toolbar/pair.rs"]
mod pair;
use gpui_liquidglass::GlassPairMotion;
use gpui_liquidglass::gpui::{
    App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, div,
    prelude::*, px, rgb, size,
};

struct Toolbar {
    motion: GlassPairMotion,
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
            .child(pair::toolbar_pair(
                44.,
                self.motion.gap(window, cx).into(),
                32.,
                move |index, _, cx| {
                    let _ = view.update(cx, |view, cx| {
                        let delta = if index == 0 { -4. } else { 4. };
                        let gap = f32::from(view.motion.target()) + delta;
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
