use gpui_liquidglass::{
    GlassButton, GlassMaterial, GlassSurface, GlassToolbarGroup,
    gpui::{App, Axis, Window, div, prelude::*, px, rgb},
};

/// The layout and material share the same edge gaps. Only the buttons own input.
pub fn toolbar(
    axis: Axis,
    diameters: &[f32],
    gaps: [f32; 2],
    spacing: f32,
    action: impl Fn(usize, &mut Window, &mut App) + Clone + 'static,
) -> impl IntoElement {
    let tools: &[&str] = if diameters.len() == 3 {
        &["Decrease", "Reset", "Increase"]
    } else {
        &["Decrease", "Increase"]
    };
    let make_button = |index: usize, name: &'static str| {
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
        GlassButton::new(index, name, move |w, cx| action(index, w, cx)).content(icon)
    };
    if diameters.iter().all(|&d| d == diameters[0]) && gaps[0] == gaps[1] {
        let mut group = GlassToolbarGroup::new("tools", px(diameters[0]))
            .axis(axis)
            .gap(px(gaps[0]))
            .spacing(px(spacing));
        for (index, &name) in tools.iter().enumerate() {
            group = group.button(make_button(index, name));
        }
        return group.into_any_element();
    }
    // Mixed diameters and independent gaps still need explicit circle geometry.
    let count = tools.len() as u8;
    let gap = gaps[0];
    let length = diameters.iter().sum::<f32>() + gaps[..tools.len() - 1].iter().sum::<f32>();
    let cross = diameters.iter().copied().fold(0., f32::max);
    let surface = GlassSurface::new(GlassMaterial::Regular, px(cross * 0.5));
    let glass = match diameters {
        &[a, b, c] if gaps[0] != gaps[1] || gap < 0. => {
            surface.circle_trio_with_gaps(axis, [a, b, c].map(px), gaps.map(px), px(spacing))
        }
        &[a, b, c] if a != b || b != c => surface.circle_trio(axis, [a, b, c].map(px), px(spacing)),
        _ if axis == Axis::Vertical => surface.vertical_group(count, px(gap), px(spacing)),
        _ => surface.horizontal_group(count, px(gap), px(spacing)),
    };
    let mut row = div()
        .relative()
        .flex_none()
        .flex()
        .items_center()
        .map(|el| match axis {
            Axis::Horizontal => el.w(px(length)).h(px(cross)),
            Axis::Vertical => el.flex_col().h(px(length)).w(px(cross)),
        })
        .child(glass);
    for (index, &name) in tools.iter().enumerate() {
        let diameter = diameters[index];
        let before = if index == 0 { 0. } else { gaps[index - 1] };
        row = row.child(
            div()
                .flex_none()
                .map(|el| match axis {
                    Axis::Horizontal => el.ml(px(before)),
                    Axis::Vertical => el.mt(px(before)),
                })
                .child(make_button(index, name).on_shared_circle(px(diameter))),
        );
    }
    row.into_any_element()
}
