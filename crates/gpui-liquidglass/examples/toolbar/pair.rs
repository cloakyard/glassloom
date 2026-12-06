use gpui_liquidglass::{
    GlassButton, GlassMaterial, GlassSurface,
    gpui::{App, Window, div, prelude::*, px, rgb, size},
};

/// The layout and material share one gap. Only the buttons own input.
pub fn toolbar_row(
    diameter: f32,
    gap: f32,
    spacing: f32,
    with_reset: bool,
    action: impl Fn(usize, &mut Window, &mut App) + Clone + 'static,
) -> impl IntoElement {
    let tools: &[&str] = if with_reset {
        &["Decrease", "Reset", "Increase"]
    } else {
        &["Decrease", "Increase"]
    };
    let count = tools.len() as u8;
    let mut row = div()
        .relative()
        .flex_none()
        .flex()
        .items_center()
        .gap(px(gap))
        .w(px(f32::from(count) * (diameter + gap) - gap))
        .h(px(diameter))
        .child(
            GlassSurface::new(GlassMaterial::Regular, px(diameter / 2.)).horizontal_group(
                count,
                px(gap),
                px(spacing),
            ),
        );
    for (index, &name) in tools.iter().enumerate() {
        let action = action.clone();
        let icon = div()
            .relative()
            .w(px(8.))
            .h(px(4.))
            .bg(rgb(0xffffff))
            .when(name == "Reset", |icon| icon.h(px(8.)))
            .when(name == "Increase", |icon| {
                icon.child(
                    div()
                        .absolute()
                        .left(px(2.))
                        .top(px(-2.))
                        .w(px(4.))
                        .h(px(8.))
                        .bg(rgb(0xffffff)),
                )
            });
        row = row.child(
            GlassButton::new(index, name, move |w, cx| action(index, w, cx))
                .on_shared_surface(size(px(diameter), px(diameter)))
                .content(icon),
        );
    }
    row
}
