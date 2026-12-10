//! Press C to change the backdrop. Pass --study for the SwiftUI comparison.
#[path = "gradients/scene.rs"]
mod scene;
use glassloom::gpui::{
    App, Application, Bounds, Context, Div, FocusHandle, KeyDownEvent, Render, Window,
    WindowBounds, WindowOptions, div, point, prelude::*, px, size,
};
use glassloom::{GlassColor, GlassGradient, GlassMaterial, GlassSurface};

struct Example {
    root: FocusHandle,
    state: usize,
    study: bool,
}
fn backdrop(w: &Window, state: usize) -> Div {
    let stops = [
        (0., GlassColor::rgb(0x193379)),
        (0.32, GlassColor::adaptive(0x229fbb, 0x068984)),
        (0.52, GlassColor::rgb(0xf3d3ac)),
        (0.68, GlassColor::rgb(0xe15a54)),
        (1., GlassColor::rgb(0x582583)),
    ];
    let gradient = match state {
        0 => GlassGradient::linear(point(0., 0.8), point(1., 0.2), stops),
        1 => GlassGradient::radial(point(0.32, 0.44), px(10.), px(260.), stops),
        _ => GlassGradient::angular(point(0.5, 0.5), -75., 360., stops),
    };
    let sample = |material, label: &'static str| {
        let (surface, ink) = GlassSurface::new(material, px(28.)).with_adaptive_foreground(w);
        div()
            .relative()
            .w(px(132.))
            .h(px(56.))
            .flex()
            .items_center()
            .justify_center()
            .child(surface)
            .child(div().text_color(ink).child(label))
    };
    div()
        .relative()
        .size_full()
        .flex()
        .items_center()
        .justify_center()
        .gap(px(16.))
        .child(div().absolute().inset_0().child(gradient))
        .child(sample(GlassMaterial::Clear, "Clear"))
        .child(sample(GlassMaterial::Regular, "Regular"))
        .child(sample(GlassMaterial::Frosted, "Frosted"))
}

impl Render for Example {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let content = if self.study {
            scene::study(w, self.state)
        } else {
            backdrop(w, self.state)
        };
        content.track_focus(&self.root).on_key_down(cx.listener(
            |view, event: &KeyDownEvent, _, cx| {
                if event.keystroke.key == "c" && !event.is_held {
                    let count = if view.study { scene::STATES.len() } else { 3 };
                    view.state = (view.state + 1) % count;
                    cx.notify();
                }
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
        let bounds = Bounds::centered(None, size(px(560.), px(360.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass gradients");
                let root = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                window.focus(&root, cx);
                #[cfg(not(gpui_accesskit))]
                window.focus(&root);
                cx.new(|_| Example {
                    state: 0,
                    root,
                    study: std::env::args().any(|arg| arg == "--study"),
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
