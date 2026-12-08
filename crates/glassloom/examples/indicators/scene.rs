use glassloom::{
    GlassGauge, GlassProgressView,
    gpui::{div, prelude::*, px, rgb},
};

pub fn scene(percent: usize, alternate: bool) -> glassloom::gpui::Div {
    let fraction = percent as f64 / 100.;
    let tint = rgb(if alternate { 0xf04f7a } else { 0xffb333 });
    let row = |y: f32| {
        div()
            .absolute()
            .left(px(60.))
            .top(px(y))
            .w(px(240.))
            .flex()
            .justify_center()
    };
    div()
        .size_full()
        .relative()
        .bg(rgb(0x388fa3))
        .child(row(60.).child(GlassProgressView::new("download", "Download", fraction).tint(tint)))
        .child(
            row(114.).child(
                GlassProgressView::new("sync", "Sync", fraction)
                    .circular()
                    .tint(tint),
            ),
        )
        .child(
            row(182.).child(GlassGauge::new("capacity", "Capacity", 0.0..=1., fraction).tint(tint)),
        )
        .child(
            row(241.).child(
                GlassGauge::new("reserve", "Reserve", 0.0..=1., fraction)
                    .circular()
                    .tint(tint),
            ),
        )
}
