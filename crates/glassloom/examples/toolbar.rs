//! Click minus or plus to vary the gap. Use --uneven or --uneven-vertical to move the middle button.
#[path = "toolbar/pair.rs"]
mod pair;
use glassloom::gpui::{
    App, Application, Axis, Bounds, Context, Render, Window, WindowBounds, WindowOptions, div,
    prelude::*, px, rgb, size,
};
use glassloom::{GlassButton, GlassPairMotion, GlassToolbarGroup};

struct Toolbar {
    motion: GlassPairMotion,
    axis: Axis,
    uneven: bool,
    eight: bool,
    backdrop: u32,
    diameters: &'static [f32],
}
impl Render for Toolbar {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let view = cx.weak_entity();
        let gap = f32::from(self.motion.gap(window, cx));
        let gaps = if self.uneven { [gap, -gap] } else { [gap; 2] };
        let root = div()
            .size_full()
            .flex()
            .items_center()
            .justify_center()
            .bg(rgb(self.backdrop));
        if self.eight {
            // One shared surface, eight separate actions. Select a gap in points.
            let mut tools = GlassToolbarGroup::new("gaps", px(48.)).gap(px(gap));
            for distance in [0, 4, 8, 12, 16, 24, 32, 48] {
                let view = view.clone();
                tools = tools.button(
                    GlassButton::new(
                        distance as usize,
                        format!("Gap {distance} pt"),
                        move |_, cx| {
                            let _ = view.update(cx, |view, cx| {
                                view.motion.set_target(px(distance as f32));
                                cx.notify();
                            });
                        },
                    )
                    .content(distance.to_string()),
                );
            }
            return root.child(tools);
        }
        root.child(pair::toolbar(
            self.axis,
            self.diameters,
            gaps,
            32.,
            move |index, _, cx| {
                let _ = view.update(cx, |view, cx| {
                    let target = f32::from(view.motion.target());
                    let gap = match index {
                        0 => target - 4.,
                        1 if view.diameters.len() == 3 => {
                            if view.uneven {
                                -8.
                            } else {
                                8.
                            }
                        }
                        _ => target + 4.,
                    };
                    let gap = if view.uneven {
                        gap.clamp(-16., 16.)
                    } else {
                        gap.clamp(0., 48.)
                    };
                    view.motion.set_target(px(gap));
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
        let eight = std::env::args().any(|arg| arg == "--eight");
        let vertical =
            std::env::args().any(|arg| matches!(arg.as_str(), "--vertical" | "--uneven-vertical"));
        let uneven =
            std::env::args().any(|arg| matches!(arg.as_str(), "--uneven" | "--uneven-vertical"));
        let bounds = Bounds::centered(
            None,
            size(
                px(if eight { 800. } else { 320. }),
                px(if vertical { 320. } else { 200. }),
            ),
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
                    motion: GlassPairMotion::new(px(if uneven { -8. } else { 8. })),
                    uneven,
                    eight,
                    backdrop: if uneven && std::env::args().any(|arg| arg == "--study") {
                        0x1f596b
                    } else {
                        0x388fa3
                    },
                    axis: if vertical {
                        Axis::Vertical
                    } else {
                        Axis::Horizontal
                    },
                    diameters: if uneven || vertical || std::env::args().any(|arg| arg == "--mixed")
                    {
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
        {
            let handle = opened.unwrap();
            if std::env::args().any(|arg| arg == "--double-buffered") {
                handle
                    .update(cx, |_, window, _| {
                        if !glassloom::GlassBuffering::Double.apply(window) {
                            eprintln!("The window does not support Metal double buffering");
                        }
                    })
                    .unwrap();
            }
        }
        cx.activate(true);
    });
}
