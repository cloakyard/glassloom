use gpui_liquidglass::{
    GlassButton, GlassMaterial, GlassSurface,
    gpui::{App, Axis, Window, div, prelude::*, px, rgb, size},
};

/// The layout and material share one gap. Only the buttons own input.
pub fn toolbar(
    axis: Axis,
    diameters: &[f32],
    gap: f32,
    spacing: f32,
    action: impl Fn(usize, &mut Window, &mut App) + Clone + 'static,
) -> impl IntoElement {
    let tools: &[&str] = if diameters.len() == 3 {
        &["Decrease", "Reset", "Increase"]
    } else {
        &["Decrease", "Increase"]
    };
    let count = tools.len() as u8;
    let length = diameters.iter().sum::<f32>() + (f32::from(count) - 1.) * gap;
    let cross = diameters.iter().copied().fold(0., f32::max);
    let surface = GlassSurface::new(GlassMaterial::Regular, px(cross * 0.5));
    let glass = match diameters {
        &[a, b, c] if a != b || b != c => surface.circle_trio(axis, [a, b, c].map(px), px(spacing)),
        _ if axis == Axis::Vertical => surface.vertical_group(count, px(gap), px(spacing)),
        _ => surface.horizontal_group(count, px(gap), px(spacing)),
    };
    let mut row = div()
        .relative()
        .flex_none()
        .flex()
        .items_center()
        .gap(px(gap))
        .map(|el| match axis {
            Axis::Horizontal => el.w(px(length)).h(px(cross)),
            Axis::Vertical => el.flex_col().h(px(length)).w(px(cross)),
        })
        .child(glass);
    for (index, &name) in tools.iter().enumerate() {
        let diameter = diameters[index];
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
