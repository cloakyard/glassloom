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

pub fn scene(percent: usize, color: u32, mode: Mode) -> glassloom::gpui::Div {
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

/// Same 288 pt track and GroupBox backdrop as the iPhone and iPad value study.
pub fn compact(
    percent: usize,
    window: &glassloom::gpui::Window,
    plain: bool,
) -> glassloom::gpui::Div {
    use glassloom::gpui::WindowAppearance;
    let dark = matches!(
        window.appearance(),
        WindowAppearance::Dark | WindowAppearance::VibrantDark
    );
    let fraction = percent as f64 / 100.;
    let row = |y: f32| {
        div()
            .absolute()
            .left(px(36.))
            .top(px(y))
            .w(px(288.))
            .flex()
            .justify_center()
    };
    div()
        .size_full()
        .relative()
        .bg(rgb(match (plain, dark) {
            (true, true) => 0,
            (true, false) => 0xffffff,
            (false, true) => 0x1c1c1e,
            (false, false) => 0xf2f2f7,
        }))
        .child(
            row(68.)
                .child(GlassProgressView::new("download", "Download", fraction).compact_linear()),
        )
        .child(row(114.).child(GlassProgressView::new("sync", "Sync", fraction).circular()))
        .child(
            row(188.).child(
                GlassGauge::new("capacity", "Capacity", 0.0..=1., fraction).compact_linear(),
            ),
        )
        .child(
            row(241.).child(GlassGauge::new("reserve", "Reserve", 0.0..=1., fraction).circular()),
        )
}
