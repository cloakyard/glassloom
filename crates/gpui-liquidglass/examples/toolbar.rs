//! Click minus or plus to vary the gap. Use --three, --mixed or --vertical for three buttons.
#[path = "toolbar/pair.rs"]
mod pair;
use gpui_liquidglass::GlassPairMotion;
use gpui_liquidglass::gpui::{
    App, Application, Axis, Bounds, Context, Render, Window, WindowBounds, WindowOptions, div,
    prelude::*, px, rgb, size,
};

struct Toolbar {
    motion: GlassPairMotion,
    axis: Axis,
    diameters: &'static [f32],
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
            .child(pair::toolbar(
                self.axis,
                self.diameters,
                self.motion.gap(window, cx).into(),
                32.,
                move |index, _, cx| {
                    let _ = view.update(cx, |view, cx| {
                        let target = f32::from(view.motion.target());
                        let gap = match index {
                            0 => target - 4.,
                            1 if view.diameters.len() == 3 => 8.,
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
        let vertical = std::env::args().any(|arg| arg == "--vertical");
        let bounds = Bounds::centered(
            None,
            size(px(320.), px(if vertical { 320. } else { 200. })),
            cx,
        );
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            move |window, cx| {
                window.set_window_title("Glass toolbar");
                cx.new(|_| Toolbar {
                    motion: GlassPairMotion::new(px(8.)),
                    axis: if vertical {
                        Axis::Vertical
                    } else {
                        Axis::Horizontal
                    },
                    diameters: if vertical || std::env::args().any(|arg| arg == "--mixed") {
                        &[36., 60., 44.]
                    } else if std::env::args().any(|arg| arg == "--three") {
                        &[44.; 3]
                    } else {
                        &[44.; 2]
                    },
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
