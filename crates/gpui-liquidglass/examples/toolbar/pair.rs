use gpui_liquidglass::{
    GlassButton, GlassMaterial, GlassSurface,
    gpui::{App, Window, div, prelude::*, px, rgb, size},
};

/// The layout and material share the same gap. Only the two buttons own input.
pub fn toolbar_pair(
    diameter: f32,
    gap: f32,
    spacing: f32,
    action: impl Fn(usize, &mut Window, &mut App) + Clone + 'static,
) -> impl IntoElement {
    let mut row = div()
        .relative()
        .flex_none()
        .flex()
        .items_center()
        .gap(px(gap))
        .w(px(2. * diameter + gap))
        .h(px(diameter))
        .child(
            GlassSurface::new(GlassMaterial::Regular, px(diameter / 2.))
                .horizontal_pair(px(gap), px(spacing)),
        );
    for (index, name) in ["Decrease", "Increase"].into_iter().enumerate() {
        let action = action.clone();
        row = row.child(
            GlassButton::new(index, name, move |w, cx| action(index, w, cx))
                .on_shared_surface(size(px(diameter), px(diameter)))
                .content(div().relative().w(px(8.)).h(px(4.)).bg(rgb(0xffffff)).when(
                    index == 1,
                    |icon| {
                        icon.child(
                            div()
                                .absolute()
                                .left(px(2.))
                                .top(px(-2.))
                                .w(px(4.))
                                .h(px(8.))
                                .bg(rgb(0xffffff)),
                        )
                    },
                )),
        );
    }
    row
}
