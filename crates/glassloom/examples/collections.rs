//! A scrollable swatch library. Run with --study and press C to replay the layout comparison.
#[path = "collections/scene.rs"]
mod scene;

use glassloom::{
    GlassButton, GlassLayers, GlassMaterial, GlassScrollAnchor, GlassScrollReader, GlassScrollView,
    GlassStack, GlassSurface,
    gpui::{
        App, Application, Bounds, Context, Div, FocusHandle, KeyDownEvent, Render, Window,
        WindowBounds, WindowOptions, div, prelude::*, px, rgb, size,
    },
};

const LANES: usize = 11;
const COUNT: usize = 1250;

struct Example {
    root: FocusHandle,
    study: Option<scene::Study>,
    reader: GlassScrollReader,
    selected: usize,
}

impl Example {
    fn palette(&self, window: &Window, cx: &Context<Self>) -> Div {
        let selected = self.selected;
        let owner = cx.weak_entity();
        let colors = GlassScrollView::vertical("colors", &self.reader, px(210.))
            .lanes(LANES)
            .gap(px(6.))
            .items(COUNT, size(px(34.), px(34.)), move |i, _, _| {
                let owner = owner.clone();
                div()
                    .id("color")
                    .cursor_pointer()
                    .size_full()
                    .rounded(px(8.))
                    .bg(rgb(scene::color(i)))
                    .when(i == selected, |cell| {
                        cell.border_2().border_color(rgb(0xffffff))
                    })
                    .on_click(move |_, _, cx| {
                        let _ = owner.update(cx, |view, cx| {
                            view.selected = i;
                            cx.notify();
                        });
                    })
            });
        let jump = |label: &'static str, i, anchor| {
            let owner = cx.weak_entity();
            GlassButton::new(label, label, move |_, cx| {
                let _ = owner.update(cx, |view, cx| {
                    view.reader.scroll_to(i, anchor);
                    cx.notify();
                });
            })
        };
        let (surface, ink) =
            GlassSurface::new(GlassMaterial::Regular, px(28.)).with_adaptive_foreground(window);
        let controls = GlassStack::horizontal()
            .w(px(434.))
            .text_color(ink)
            .child(
                div()
                    .size(px(20.))
                    .rounded_full()
                    .bg(rgb(scene::color(selected))),
            )
            .child(format!("#{:06X}", scene::color(selected)))
            .spacer(px(8.))
            .child(jump("First", 0, GlassScrollAnchor::Start))
            .child(jump("Selected", selected, GlassScrollAnchor::Center))
            .child(jump("Last", COUNT - 1, GlassScrollAnchor::End));
        div()
            .size_full()
            .flex()
            .items_center()
            .justify_center()
            .bg(rgb(0x193454))
            .child(
                GlassLayers::new()
                    .w(px(474.))
                    .h(px(298.))
                    .child(surface)
                    .child(
                        GlassStack::vertical()
                            .gap(px(16.))
                            .child(controls)
                            .child(colors),
                    ),
            )
    }
}

impl Render for Example {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let content = match &self.study {
            Some(study) => study.render(w),
            None => self.palette(w, cx),
        };
        content
            .track_focus(&self.root)
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|view, event: &KeyDownEvent, _, cx| {
                if view.study.is_none() {
                    let index = match event.keystroke.key.as_str() {
                        "left" => view.selected.saturating_sub(1),
                        "right" => view.selected + 1,
                        "up" => view.selected.saturating_sub(LANES),
                        "down" => view.selected + LANES,
                        "home" => 0,
                        "end" => COUNT - 1,
                        _ => return,
                    };
                    view.selected = index.min(COUNT - 1);
                    view.reader
                        .scroll_to(view.selected, GlassScrollAnchor::Center);
                    cx.notify();
                } else if event.keystroke.key == "c"
                    && let Some(study) = &mut view.study
                {
                    study.advance();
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
        let bounds = Bounds::centered(None, size(px(520.), px(352.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass collections");
                let root = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                window.focus(&root, cx);
                #[cfg(not(gpui_accesskit))]
                window.focus(&root);
                cx.new(|_| Example {
                    selected: 1,
                    reader: GlassScrollReader::new(),
                    study: std::env::args()
                        .any(|arg| arg == "--study")
                        .then(scene::Study::default),
                    root,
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
