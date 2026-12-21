//! Pixel fixture for ports/linux/field_appearance.py. Synthetic input only.
use glassloom::{
    GlassSearch, GlassSecureField, GlassTextEditor, GlassTextField,
    gpui::{
        App, Application, Bounds, Context, Entity, Focusable, KeyDownEvent, Render, Window,
        WindowAppearance, WindowBounds, WindowOptions, div, prelude::*, px, rgb, rgba, size,
    },
};

fn dark(window: &Window) -> bool {
    matches!(
        window.appearance(),
        WindowAppearance::Dark | WindowAppearance::VibrantDark
    )
}

struct Fields {
    prompt: u32,
    plain: Entity<GlassTextField>,
    secure: Entity<GlassSecureField>,
    note: Entity<GlassTextEditor>,
    search: Entity<GlassSearch>,
}

impl Render for Fields {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let row = |x, y, width| div().absolute().left(px(x)).top(px(y)).w(px(width));
        div()
            .relative()
            .size_full()
            .bg(rgb(0x777777))
            .child(
                div()
                    .absolute()
                    .inset(px(6.))
                    .rounded(px(16.))
                    .bg(rgba(if dark(window) { 0x00000073 } else { 0xffffff73 })),
            )
            .on_key_down(cx.listener(|fields, event: &KeyDownEvent, _, cx| {
                // Change only one property at a time while the caret or
                // selection is visible. F5 replaces the underlying values.
                let key = event.keystroke.key.as_str();
                macro_rules! apply {
                    ($entity:expr, $reset:ident) => {
                        $entity.update(cx, |input, cx| match key {
                            "f1" => input.set_placeholder_color(None, cx),
                            "f2" => {
                                input.set_placeholder_color(Some(rgb(fields.prompt).into()), cx)
                            }
                            "f3" => input.set_focus_ring(true, cx),
                            "f4" => input.set_focus_ring(false, cx),
                            "f5" => input.$reset("", cx),
                            _ => (),
                        })
                    };
                }
                apply!(fields.plain, set_text);
                apply!(fields.secure, set_text);
                apply!(fields.note, set_text);
                apply!(fields.search, set_query);
            }))
            .child(row(20., 20., 280.).child(self.plain.clone()))
            .child(row(20., 72., 280.).child(self.secure.clone()))
            .child(row(20., 124., 280.).child(self.note.clone()))
            .child(row(12., 188., 296.).child(self.search.clone()))
    }
}

fn main() {
    Application::with_platform(gpui_linux::current_platform(false)).run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(320.), px(252.)), cx);
        cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glassloom field appearance");
                cx.new(|cx| {
                    let prompt = if dark(window) { 0xff98ad } else { 0x94002c };
                    let plain = cx.new(|cx| {
                        GlassTextField::new("Name", window, cx)
                            .placeholder_color(rgb(prompt))
                            .focus_ring(false)
                    });
                    plain.read(cx).focus_handle(cx).focus(window, cx);
                    Fields {
                        prompt,
                        plain,
                        secure: cx.new(|cx| {
                            GlassSecureField::new("Password", window, cx)
                                .placeholder_color(rgb(prompt))
                                .focus_ring(false)
                        }),
                        note: cx.new(|cx| {
                            GlassTextEditor::new("Notes", window, cx)
                                .height(px(44.))
                                .placeholder_color(rgb(prompt))
                                .focus_ring(false)
                        }),
                        search: cx.new(|cx| {
                            GlassSearch::new("Search", window, cx)
                                .placeholder_color(rgb(prompt))
                                .focus_ring(false)
                        }),
                    }
                })
            },
        )
        .detach_and_log_err(cx);
        cx.activate(true);
    });
}
