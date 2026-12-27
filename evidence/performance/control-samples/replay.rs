// Scripted input, with each animation sampled only at the archived frame times.
#![allow(dead_code)]
mod spring;
use spring::GlassSpring;
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};
use std::time::{Duration, Instant};
static CLOCKS: AtomicUsize = AtomicUsize::new(0);
static BLENDS: AtomicUsize = AtomicUsize::new(0);

trait Clock {
    fn counted_age(self, start: Instant) -> Duration;
}
impl Clock for Instant {
    fn counted_age(self, start: Instant) -> Duration {
        CLOCKS.fetch_add(1, Relaxed);
        self.saturating_duration_since(start)
    }
}

mod slider {
    use super::*;
    // Slider motion uses the GPUI f32 newtype only for equality and subtraction.
    type Pixels = f32;
    include!("slider.rs");

    pub fn report(s: &GlassSliderThumb, t: Instant) {
        let (f, speed, rate, moving) = s.motion(t, false);
        println!(
            "{:?} {moving}",
            [f.lift, f.strain, speed, rate].map(f32::to_bits)
        );
    }
}

mod switch {
    use super::*;
    include!("switch.rs");

    pub fn report(s: &GlassSwitchThumb, t: Instant) {
        let (f, moving) = s.sample(t);
        println!(
            "{:?} {moving}",
            [f.lift, f.position, f.stretch, f.track_press].map(f32::to_bits)
        );
    }
}

mod toolbar {
    use super::*;
    use std::cell::Cell;
    type CheckState = ();
    include!("toolbar.rs");

    pub fn report(f: &mut Feedback, tracking: Tracking, t: Instant, dark: bool, hovered: bool) {
        let frame = f.frame(tracking, None, dark, false, t);
        let opacity = f.opacity_at(t, hovered);
        println!(
            "{} {} {}",
            frame.lift.to_bits(),
            opacity.to_bits(),
            frame.moving
        );
    }
}

fn main() {
    use switch::GlassSwitchMotion::Glass;
    use toolbar::Tracking;
    let start = Instant::now();
    let mut lines = std::io::stdin().lines();
    while let Some(header) = lines.next() {
        let header = header.unwrap();
        let (family, appearance) = header.split_once(' ').unwrap();
        let dark = appearance == "dark";
        let mut slider = slider::GlassSliderThumb::default();
        let mut switch = switch::GlassSwitchThumb::new(false, start);
        let mut toolbar = toolbar::Feedback::new(dark, start);
        let (mut held, mut checked, mut hover) = (false, false, false);
        let mut release = None;
        let mut tracking = Tracking::Idle;
        for row in lines.by_ref() {
            let line = row.unwrap();
            if line == "end" {
                break;
            }
            let mut fields = line.split_whitespace();
            let t = start + Duration::from_nanos(fields.next().unwrap().parse().unwrap());
            let action = fields.next().unwrap();
            let x: f32 = fields.next().unwrap().parse().unwrap();
            match (family, action) {
                ("slider", "press") => slider.press_at(x, t),
                ("slider", "move") => slider.move_at(x, t),
                ("slider", "release") => slider.release_at(t),
                ("slider", "frame") => slider::report(&slider, t),
                ("switch", "press") => {
                    if let Some(up) = release.take() {
                        switch.release_at(checked, up, Glass);
                    }
                    held = true;
                    switch.press_at(checked, t, Glass);
                }
                ("switch", "move") => switch.drag_at(x > 0., t, Glass),
                ("switch", "release") => {
                    held = false;
                    checked = x > 0.;
                    release = Some(t);
                }
                ("switch", "frame") => {
                    // SwitchInput follows the host's accepted value at each idle render.
                    if !held {
                        switch.release_at(checked, release.take().unwrap_or(t), Glass);
                    }
                    switch::report(&switch, t);
                }
                ("toolbar", "frame") => toolbar::report(&mut toolbar, tracking, t, dark, hover),
                ("toolbar", action) => {
                    hover = x > 0.;
                    tracking = match action {
                        "down" => Tracking::down(None),
                        "drag" => tracking.moved(true, hover),
                        "move" | "up" => Tracking::Idle,
                        _ => unreachable!(),
                    };
                    toolbar.track(tracking, t);
                }
                _ => unreachable!(),
            }
        }
        println!(
            "counts {} {}",
            CLOCKS.swap(0, Relaxed),
            BLENDS.swap(0, Relaxed)
        );
    }
}
