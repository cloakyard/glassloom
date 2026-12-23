use glassloom::{
    GlassGauge, GlassProgressView,
    gpui::{div, prelude::*, px, rgb},
};

use std::time::{Duration, Instant};

#[derive(Clone, Copy)]
pub enum Mode {
    Known,
    Waiting(bool),
    Timer {
        start: Instant,
        down: bool,
        reduced: bool,
    },
}

impl Mode {
    pub fn timer(down: bool, reduced: bool) -> Self {
        Self::Timer {
            start: Instant::now(),
            down,
            reduced,
        }
    }
}

pub fn progress(
    id: &'static str,
    label: &'static str,
    fraction: f64,
    mode: Mode,
) -> GlassProgressView {
    match mode {
        Mode::Timer {
            start,
            down,
            reduced,
        } => GlassProgressView::timer_interval(id, label, start..=start + Duration::from_secs(2))
            .counts_down(down)
            .reduce_motion(reduced),
        Mode::Waiting(reduced) => {
            GlassProgressView::indeterminate(id, label).reduce_motion(reduced)
        }
        Mode::Known => GlassProgressView::new(id, label, fraction),
    }
}

pub fn scene(percent: usize, alternate: bool, mode: Mode) -> glassloom::gpui::Div {
    tinted_scene(percent, if alternate { 0xf04f7a } else { 0xffb333 }, mode)
}

pub fn tinted_scene(percent: usize, color: u32, mode: Mode) -> glassloom::gpui::Div {
    let fraction = percent as f64 / 100.;
    let tint = rgb(color);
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
        .child(row(60.).child(progress("download", "Download", fraction, mode).tint(tint)))
        .child(
            row(114.).child(
                progress("sync", "Sync", fraction, mode)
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
