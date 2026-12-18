//! One placement for the full-size Metal probe and the cropped Layers workbench.
//! The gap changes the pair's width, never its center or the foreground marker.
use super::pair;
use glassloom::gpui::{App, Axis, Window, div, prelude::*, px, rgb};

pub fn group(
    center: (f32, f32),
    side: i32,
    gap: f32,
    action: impl Fn(usize, &mut Window, &mut App) + Clone + 'static,
) -> impl IntoElement {
    div()
        .id(("pair", (side + 1) as usize))
        .absolute()
        .left(px(center.0 + side as f32 * 36. - (88. + gap) * 0.5))
        .top(px(center.1 + side as f32 * 8. - 22.))
        .child(pair::toolbar(
            Axis::Horizontal,
            &[44.; 2],
            [gap; 2],
            32.,
            action,
        ))
}

pub fn marker(center: (f32, f32)) -> impl IntoElement {
    div()
        .absolute()
        .left(px(center.0 - 2.))
        .top(px(center.1 - 2.))
        .size(px(4.))
        .bg(rgb(0x33cc99))
}
