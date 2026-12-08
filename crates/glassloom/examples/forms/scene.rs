use glassloom::{
    GlassForm, GlassGroup, GlassGroupBox, GlassLabeledContent, GlassSwitch,
    gpui::{App, Div, MouseButton, Window, WindowAppearance, div, prelude::*, px, rgb, rgba},
};

fn tile(color: u32, w: f32, h: f32, name: &'static str) -> Div {
    div()
        .flex_none()
        .w(px(w))
        .h(px(h))
        .bg(rgb(color))
        .on_mouse_down(MouseButton::Left, move |_, _, _| {
            println!("form hit {name}")
        })
}

pub fn panel(
    window: &Window,
    state: usize,
    sounds: bool,
    on_change: impl Fn(bool, &mut Window, &mut App) + 'static,
) -> Div {
    let dark = matches!(
        window.appearance(),
        WindowAppearance::Dark | WindowAppearance::VibrantDark
    );
    let board = div()
        .relative()
        .size_full()
        .bg(rgb(if dark { 0x292929 } else { 0xf0f0f0 }))
        .text_size(px(13.))
        .line_height(px(16.))
        .text_color(rgba(if dark { 0xffffffd9 } else { 0x000000d9 }));
    if state == 3 {
        let form = GlassForm::columns()
            .row(GlassLabeledContent::text("Delivery", "Immediately"))
            .row(GlassLabeledContent::text("Preview", "When unlocked"))
            .row(
                GlassLabeledContent::new(
                    "Play sounds",
                    GlassSwitch::new("sounds", "Play sounds", sounds, on_change),
                )
                .centered(),
            );
        return board
            .flex()
            .items_center()
            .justify_center()
            .child(div().w(px(360.)).child(
                GlassGroupBox::new("Notifications").child(div().w_full().p(px(12.)).child(form)),
            ));
    }
    let rtl = state == 2;
    let compact = state == 1;
    let width = if compact { 256. } else { 472. };
    let frame = |y| div().absolute().top(px(y)).left(px(24.)).w(px(width));
    let (red, green, blue) = (0xff4040, 0x1fcc80, 0x2673ff);
    let nested = div()
        .flex()
        .w_full()
        .when(rtl, |d| d.justify_end())
        .child(tile(blue, 56., 18., "nested"));
    let inner = GlassGroupBox::new(tile(green, 48., 12., "inner")).child(nested);
    let outer = GlassGroupBox::new(tile(red, 72., 14., "outer"));
    let group = GlassGroup::new()
        .child(tile(red, 34., 12., "group-a"))
        .child(tile(green, 46., 18., "group-b"))
        .each(|member| div().px(px(4.)).child(member));
    let siblings = frame(102.)
        .flex()
        .gap(px(6.))
        .items_center()
        .justify_center()
        .when(rtl, |d| d.flex_row_reverse())
        .children(group)
        .child(tile(blue, 28., 14., "sibling"));
    let form = GlassForm::columns()
        .rows([
            GlassLabeledContent::new(
                tile(red, 44., 12., "first-label"),
                tile(blue, 72., 24., "first"),
            ),
            GlassLabeledContent::new(
                tile(green, if compact { 68. } else { 96. }, 20., "second-label"),
                tile(blue, 40., 16., "second"),
            ),
        ])
        .row(GlassLabeledContent::new(
            tile(red, 64., 14., "third-label"),
            tile(blue, 52., 20., "third"),
        ));
    let pair =
        GlassLabeledContent::new(tile(red, 80., 14., "label"), tile(green, 60., 22., "value"));
    board
        .child(frame(16.).child(if rtl {
            outer.mirrored().child(inner.mirrored())
        } else {
            outer.child(inner)
        }))
        .child(siblings)
        .child(frame(142.).child(if rtl { form.mirrored() } else { form }))
        .child(frame(300.).child(if rtl { pair.mirrored() } else { pair }))
}
