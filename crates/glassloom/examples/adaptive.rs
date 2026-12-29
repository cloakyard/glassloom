//! Resize the window to change the caption and the length of its progress line.
//! Pass --focus-study for the editable row, or --study for the size and hit sweep.
#[path = "adaptive/editors.rs"]
mod editors;
#[path = "adaptive/scene.rs"]
mod scene;
use glassloom::{
    GlassGeometryReader, GlassLayers, GlassMaterial, GlassSurface, GlassViewThatFits,
    gpui::{
        App, Application, Bounds, Context, FocusHandle, KeyDownEvent, Render, Window, WindowBounds,
        WindowOptions, div, prelude::*, px, rgb, size,
    },
};

struct Example {
    root: FocusHandle,
    study: bool,
    step: usize,
}

impl Render for Example {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let content = if self.study {
            scene::study(w, self.step)
        } else {
            let (surface, ink) =
                GlassSurface::new(GlassMaterial::Regular, px(24.)).with_adaptive_foreground(w);
            let caption = GlassViewThatFits::horizontal()
                .child("Syncing your photo library   ·   12 of 16 albums")
                .child("Syncing   ·   12 of 16")
                .child("75%");
            div()
                .size_full()
                .flex()
                .items_center()
                .justify_center()
                .px(px(24.))
                .bg(rgb(0x28688c))
                .child(
                    GlassLayers::new().w_full().h(px(84.)).child(surface).child(
                        div()
                            .size_full()
                            .p(px(16.))
                            .text_color(ink)
                            .child(div().w_full().h(px(40.)).child(caption))
                            .child(div().w_full().h(px(3.)).child(GlassGeometryReader::new(
                                move |g| div().w(g.frame.size.width * 0.75).h_full().bg(ink),
                            ))),
                    ),
                )
        };
        content.track_focus(&self.root).on_key_down(cx.listener(
            |view, event: &KeyDownEvent, _, cx| {
                if view.study && event.keystroke.key == "c" {
                    view.step = (view.step + 1) % scene::STEPS.lines().count();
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
        if std::env::args().any(|arg| arg == "--focus-study") {
            let bounds = Bounds::centered(None, size(px(520.), px(380.)), cx);
            let opened = cx.open_window(
                WindowOptions {
                    #[cfg(target_os = "macos")]
                    titlebar: None,
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    w.set_window_title("Glassloom adaptive editors");
                    cx.new(|cx| editors::Address::new(w, cx))
                },
            );
            #[cfg(gpui_accesskit)]
            opened.detach_and_log_err(cx);
            #[cfg(not(gpui_accesskit))]
            opened.unwrap();
            cx.activate(true);
            return;
        }
        let study = std::env::args().any(|a| a == "--study");
        let bounds = Bounds::centered(
            None,
            if study {
                size(px(584.), px(364.))
            } else {
                size(px(520.), px(260.))
            },
            cx,
        );
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            move |window, cx| {
                window.set_window_title("Glass adaptive");
                let root = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                window.focus(&root, cx);
                #[cfg(not(gpui_accesskit))]
                window.focus(&root);
                cx.new(|_| Example {
                    root,
                    study,
                    step: 0,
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
