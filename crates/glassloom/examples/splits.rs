//! A resizable sidebar and a preview with a second divider. Press R to mirror the sidebar.
#[path = "splits/scene.rs"]
mod scene;
use glassloom::{
    GlassButton, GlassLayers, GlassLayoutDirection, GlassMaterial, GlassSplitView, GlassSurface,
    gpui::{
        App, Application, Bounds, Context, FocusHandle, KeyDownEvent, Render, Window, WindowBounds,
        WindowOptions, div, prelude::*, px, rgb, size,
    },
};

struct Example {
    root: FocusHandle,
    study: bool,
    rtl: bool,
}
impl Render for Example {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let content = if self.study {
            scene::study(w)
        } else {
            let pane = |text: &'static str, color| {
                div()
                    .size_full()
                    .flex()
                    .items_center()
                    .justify_center()
                    .bg(rgb(color))
                    .text_color(rgb(0xffffff))
                    .child(text)
            };
            let (surface, ink) =
                GlassSurface::new(GlassMaterial::Regular, px(20.)).with_adaptive_foreground(w);
            let preview = div()
                .size_full()
                .flex()
                .items_center()
                .justify_center()
                .bg(rgb(0x23617d))
                .child(
                    GlassLayers::new()
                        .w(px(150.))
                        .h(px(52.))
                        .child(surface)
                        .child(div().text_color(ink).child("Preview")),
                );
            let detail = GlassSplitView::vertical("detail", preview, pane("Notes", 0x344764))
                .minimums(px(100.), px(60.))
                .label("Preview height");
            div().size_full().child(
                GlassSplitView::horizontal("workspace", pane("Library", 0x182940), detail)
                    .layout_direction(if self.rtl {
                        GlassLayoutDirection::RightToLeft
                    } else {
                        GlassLayoutDirection::LeftToRight
                    })
                    .initial_size(px(170.))
                    .minimums(px(100.), px(180.))
                    .label("Library width"),
            )
        };
        content
            .track_focus(&self.root)
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|s, e: &KeyDownEvent, _, cx| {
                if !s.study && e.keystroke.key == "r" && e.keystroke.modifiers == Default::default()
                {
                    s.rtl = !s.rtl;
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
        let study = std::env::args().any(|a| a == "--study");
        let bounds = Bounds::centered(
            None,
            if study {
                size(px(448.), px(352.))
            } else {
                size(px(720.), px(480.))
            },
            cx,
        );
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            move |window, cx| {
                window.set_window_title("Glass splits");
                let root = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                window.focus(&root, cx);
                #[cfg(not(gpui_accesskit))]
                window.focus(&root);
                cx.new(|_| Example {
                    root,
                    study,
                    rtl: false,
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
