//! R mirrors the sidebar, E shares space equally, 0 restores the original sizes.
//! Set GLASSLOOM_PANES_DIR to an existing app directory to remember both axes.
#[path = "splits/layout.rs"]
mod layout;
#[path = "support/pane_file.rs"]
mod pane_file;
#[path = "splits/scene.rs"]
mod scene;
use glassloom::{
    GlassButton, GlassLayers, GlassLayoutDirection, GlassMaterial, GlassSplitView, GlassSurface,
    gpui::{
        App, Application, Bounds, Context, FocusHandle, KeyDownEvent, Render, Window, WindowBounds,
        WindowOptions, div, prelude::*, px, rgb, size,
    },
};

use layout::Sizes;
use pane_file::Store;

struct Example {
    sizes: Sizes,
    revision: u64,
    store: Store<Sizes>,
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
            let inner = cx.weak_entity();
            let outer = inner.clone();
            let detail = GlassSplitView::vertical("detail", preview, pane("Notes", 0x344764))
                .minimums(px(100.), px(60.))
                .label("Preview height")
                .controlled_size(self.sizes.preview_height.map(px))
                .resize_revision(self.revision)
                .on_resize(move |height, _, cx| {
                    let _ = inner.update(cx, |s, cx| {
                        s.sizes.preview_height = Some(height.into());
                        s.store.save(s.sizes);
                        println!("resized preview {}", f32::from(height));
                        cx.notify();
                    });
                });
            div().size_full().child(
                GlassSplitView::horizontal("workspace", pane("Library", 0x182940), detail)
                    .layout_direction(if self.rtl {
                        GlassLayoutDirection::RightToLeft
                    } else {
                        GlassLayoutDirection::LeftToRight
                    })
                    .controlled_size(self.sizes.library_width.map(px))
                    .resize_revision(self.revision)
                    .on_resize(move |width, _, cx| {
                        let _ = outer.update(cx, |s, cx| {
                            s.sizes.library_width = Some(width.into());
                            s.store.save(s.sizes);
                            println!("resized library {}", f32::from(width));
                            cx.notify();
                        });
                    })
                    .minimums(px(100.), px(180.))
                    .label("Library width"),
            )
        };
        content
            .track_focus(&self.root)
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|s, e: &KeyDownEvent, _, cx| {
                if s.study || e.keystroke.modifiers != Default::default() {
                    return;
                }
                match e.keystroke.key.as_str() {
                    "r" => s.rtl = !s.rtl,
                    "0" | "e" => {
                        s.sizes = if e.keystroke.key == "e" {
                            Sizes::EQUAL
                        } else {
                            Sizes::INITIAL
                        };
                        s.revision = s.revision.wrapping_add(1);
                        s.store.save(s.sizes);
                    }
                    _ => return,
                }
                cx.notify();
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
                let (store, initial) = Store::<Sizes>::open(cx);
                cx.new(|_| Example {
                    store,
                    sizes: initial.unwrap_or(Sizes::INITIAL),
                    revision: 0,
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
