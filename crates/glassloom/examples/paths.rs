//! Drag the slider to redraw the waves behind glass.
//! In --study mode press C to change padding, winding and drawing order.
#[path = "paths/scene.rs"]
mod scene;
#[path = "paths/stamps.rs"]
mod stamps;
use glassloom::gpui::{
    App, Application, Bounds, Context, Div, FillRule, FocusHandle, KeyDownEvent, Render, Window,
    WindowBounds, WindowOptions, div, point, prelude::*, px, rgb, size,
};
use glassloom::{
    GlassButton, GlassCanvas, GlassColor, GlassGradient, GlassMaterial, GlassPath, GlassSlider,
    GlassSurface,
};

struct Example {
    root: FocusHandle,
    state: usize,
    study: bool,
    amplitude: f64,
}
impl Example {
    fn waves(&self, w: &Window, cx: &Context<Self>) -> Div {
        let amplitude = self.amplitude as f32 / 100.;
        let sky = GlassGradient::linear(
            point(0., 0.),
            point(0.8, 1.),
            [
                (0., GlassColor::rgb(0x302766)),
                (0.5, GlassColor::rgb(0xe66b66)),
                (1., GlassColor::rgb(0xffd186)),
            ],
        );
        let sea = GlassCanvas::new(move |draw, size| {
            let p = |x, y| point(size.width * x, size.height * y);
            for (base, shift, ink) in [
                (0.47, 0.38, 0x89e2da),
                (0.58, -0.42, 0x1ba8bb),
                (0.7, 0.35, 0x1064a8),
                (0.82, -0.32, 0x162f68),
            ] {
                let height = shift * amplitude;
                let mut crest = GlassPath::new();
                crest.move_to(p(0., base));
                crest.cubic_to(p(0.19, base - height), p(0.31, base + height), p(0.5, base));
                crest.cubic_to(p(0.69, base - height), p(0.81, base + height), p(1., base));
                crest.line_to(p(1., 1.));
                crest.line_to(p(0., 1.));
                crest.close();
                draw.fill(&crest, rgb(ink), FillRule::NonZero);
            }
        });
        let view = cx.weak_entity();
        let slider = GlassSlider::new(
            "height",
            "Wave height",
            0.0..=100.0,
            self.amplitude,
            move |value, _, cx| {
                let _ = view.update(cx, |view, cx| {
                    view.amplitude = value;
                    cx.notify();
                });
            },
        )
        .step(5.);
        let (surface, ink) = GlassSurface::new(GlassMaterial::Regular, px(32.))
            .continuous_corners(true)
            .with_adaptive_foreground(w);
        let panel = div()
            .relative()
            .w_full()
            .max_w(px(336.))
            .h(px(112.))
            .flex()
            .items_center()
            .justify_center()
            .child(surface)
            .child(
                div()
                    .w_full()
                    .px(px(26.))
                    .text_color(ink)
                    .flex()
                    .flex_col()
                    .gap(px(8.))
                    .child(
                        div()
                            .flex()
                            .justify_between()
                            .child("Wave height")
                            .child(format!("{:.0}%", self.amplitude)),
                    )
                    .child(slider),
            );
        div()
            .relative()
            .size_full()
            .flex()
            .items_center()
            .justify_center()
            .px(px(20.))
            .child(div().absolute().inset_0().child(sky))
            .child(div().absolute().inset_0().child(sea))
            .child(panel)
    }
}

impl Render for Example {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let content = if self.study {
            scene::study(w, self.state)
        } else {
            self.waves(w, cx)
        };
        content
            .on_key_down(GlassButton::handle_tab)
            .track_focus(&self.root)
            .on_key_down(cx.listener(|view, event: &KeyDownEvent, _, cx| {
                if view.study && event.keystroke.key == "c" && !event.is_held {
                    view.state = (view.state + 1) % scene::STATES.len();
                    cx.notify();
                }
            }))
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(560.), px(360.)), cx);
        let mut opts = WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(bounds)),
            ..Default::default()
        };
        let stamps = std::env::args().any(|a| a == "--drawing-study");
        if stamps
            || (std::env::args().any(|a| a == "--study")
                && std::env::args().any(|a| a == "--guest"))
        {
            opts.titlebar = None;
        }
        if stamps {
            let opened = cx.open_window(opts, |window, cx| {
                window.set_window_title("Glass paths");
                cx.new(|cx| stamps::Stamps::new(window, cx, true))
            });
            #[cfg(gpui_accesskit)]
            opened.detach_and_log_err(cx);
            #[cfg(not(gpui_accesskit))]
            opened.unwrap();
            cx.activate(true);
            return;
        }
        let opened = cx.open_window(opts, |window, cx| {
            window.set_window_title("Glass paths");
            let root = cx.focus_handle().tab_stop(false);
            #[cfg(gpui_accesskit)]
            window.focus(&root, cx);
            #[cfg(not(gpui_accesskit))]
            window.focus(&root);
            cx.new(|_| Example {
                state: 0,
                root,
                study: std::env::args().any(|a| a == "--study"),
                amplitude: 65.,
            })
        });
        #[cfg(gpui_accesskit)]
        opened.detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        opened.unwrap();
        cx.activate(true);
    });
}
