use glassloom::{
    GlassTextField,
    gpui::{
        Context, Entity, Focusable, Hsla, Pixels, Render, Size, Window, WindowAppearance, div,
        prelude::*, px, rgb, rgba,
    },
};

pub fn size() -> Size<Pixels> {
    Size {
        width: px(400.),
        height: px(224.),
    }
}

fn dark(window: &Window) -> bool {
    matches!(
        window.appearance(),
        WindowAppearance::Dark | WindowAppearance::VibrantDark
    )
}

pub fn secondary(window: &Window) -> Hsla {
    rgb(if dark(window) { 0xdadade } else { 0x414146 }).into()
}

pub struct Cards {
    pub fields: [Entity<GlassTextField>; 2],
}

impl Cards {
    pub fn new(window: &mut Window, cx: &mut Context<Self>) -> Self {
        let fields = ["Track title", "Artist name"].map(|prompt| {
            let field = cx.new(|cx| {
                GlassTextField::new(prompt, window, cx)
                    .placeholder_color(secondary(window))
                    .focus_ring(false)
            });
            // Only focus changes need to invalidate the surrounding card.
            let focus = field.focus_handle(cx);
            cx.on_focus(&focus, window, |_, _, cx| cx.notify()).detach();
            cx.on_blur(&focus, window, |_, _, cx| cx.notify()).detach();
            field
        });
        cx.observe_window_appearance(window, |cards: &mut Self, window, cx| {
            for field in &cards.fields {
                field.update(cx, |field, cx| {
                    field.set_placeholder_color(Some(secondary(window)), cx)
                });
            }
            cx.notify();
        })
        .detach();
        Self { fields }
    }
}

impl Render for Cards {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let (backdrops, tint, focus) = if dark(window) {
            ([0x284261, 0x54382d], 0x00000000, 0x93cdff)
        } else {
            ([0xb9d6ee, 0xf2d3b4], 0xffffff00, 0x004c9d)
        };
        let rows = self.fields.iter().enumerate().map(|(i, field)| {
            let focused = field.focus_handle(cx).is_focused(window);
            div()
                .flex_1()
                .w_full()
                .flex()
                .items_center()
                .justify_center()
                .px(px(24.))
                .bg(rgb(backdrops[i]))
                .child(
                    div()
                        .flex()
                        .items_center()
                        .w(px(304.))
                        .max_w_full()
                        .h(px(64.))
                        .px(px(18.))
                        .rounded(px(18.))
                        .bg(rgba(tint | [0x66, 0x80][i]))
                        .border_2()
                        .border_color(rgba(0))
                        .when(focused, |card| card.border_color(rgb(focus)))
                        .child(field.clone()),
                )
        });
        div()
            .size_full()
            .flex()
            .flex_col()
            .text_size(px(13.))
            .line_height(px(16.))
            .children(rows)
    }
}
