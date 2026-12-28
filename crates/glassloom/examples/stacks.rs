//! A glass preferences panel. In --study mode C switches between mirrored compact and wide layouts.
//! Run with --focus-study for two editable rows that accept Tab even with Keyboard Navigation off.
#[path = "stacks/scene.rs"]
mod scene;

use glassloom::{
    GlassButton, GlassLayers, GlassMaterial, GlassStack, GlassSurface, GlassSwitch, GlassTextField,
    gpui::{
        App, Application, Bounds, Context, Div, Entity, FocusHandle, KeyDownEvent, Render, Window,
        WindowBounds, WindowOptions, div, prelude::*, px, rgb, size,
    },
};

struct Example {
    root: FocusHandle,
    study: bool,
    compact: bool,
    settings: [bool; 2],
    fields: Option<[Entity<GlassTextField>; 2]>,
}

impl Example {
    fn row(&self, label: &'static str, i: usize, cx: &Context<Self>) -> GlassStack {
        if let Some(fields) = &self.fields {
            return GlassStack::horizontal()
                .w_full()
                .child(["Name", "City"][i])
                .spacer(px(16.))
                .child(div().w(px(168.)).child(fields[i].clone()));
        }
        let owner = cx.weak_entity();
        GlassStack::horizontal()
            .w_full()
            .child(label)
            .spacer(px(16.))
            .child(GlassSwitch::new(
                label,
                label,
                self.settings[i],
                move |checked, _, cx| {
                    let _ = owner.update(cx, |view, cx| {
                        view.settings[i] = checked;
                        cx.notify();
                    });
                },
            ))
    }

    fn panel(&self, window: &Window, cx: &Context<Self>) -> Div {
        let (surface, ink) =
            GlassSurface::new(GlassMaterial::Regular, px(24.)).with_adaptive_foreground(window);
        let settings = GlassStack::vertical()
            .w(px(288.))
            .gap(px(16.))
            .text_size(px(13.))
            .line_height(px(16.))
            .text_color(ink)
            .child(self.row("Show previews", 0, cx))
            .divider()
            .child(self.row("Play sounds", 1, cx));
        div()
            .relative()
            .size_full()
            .flex()
            .items_center()
            .justify_center()
            .bg(rgb(0x205978))
            .child(
                div()
                    .absolute()
                    .size(px(330.))
                    .top(px(-60.))
                    .left(px(-10.))
                    .rounded_full()
                    .bg(rgb(0x348f98)),
            )
            .child(
                GlassLayers::new()
                    .w(px(336.))
                    .h(px(136.))
                    .child(surface)
                    .child(settings),
            )
    }
}

impl Render for Example {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let content = if self.study {
            scene::study(w, self.compact)
        } else {
            self.panel(w, cx)
        };
        content
            .track_focus(&self.root)
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|view, event: &KeyDownEvent, _, cx| {
                if view.study && event.keystroke.key == "c" {
                    view.compact = !view.compact;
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
                window.set_window_title("Glass stacks");
                let root = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                window.focus(&root, cx);
                #[cfg(not(gpui_accesskit))]
                window.focus(&root);
                let fields = std::env::args().any(|arg| arg == "--focus-study").then(|| {
                    ["Enter name", "Enter city"]
                        .map(|label| cx.new(|cx| GlassTextField::new(label, window, cx)))
                });
                cx.new(|_| Example {
                    fields,
                    settings: [true, false],
                    compact: false,
                    study: std::env::args().any(|arg| arg == "--study"),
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
