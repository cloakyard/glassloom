//! Time-based motion for two toolbar controls sharing the same gap.
use gpui::{App, Pixels, Window, px};
use std::time::Instant;

/// The layout gap of a horizontal pair. Store one instance in the owning view.
/// An interruption starts at the last gap handed to the layout.
pub struct GlassPairMotion {
    target: f32,
    from: f32,
    presented: f32,
    reversing: bool,
    start: Instant,
}

impl GlassPairMotion {
    pub fn new(gap: Pixels) -> Self {
        let gap = f32::from(gap);
        let gap = if gap.is_finite() { gap } else { 0. };
        Self {
            target: gap,
            from: gap,
            presented: gap,
            reversing: false,
            start: Instant::now(),
        }
    }

    /// Use the destination for incremental commands, including rapid repeat presses.
    pub fn target(&self) -> Pixels {
        px(self.target)
    }

    /// Start or interrupt a transition. Notify the owning view after changing the target.
    pub fn set_target(&mut self, gap: Pixels) {
        self.retarget(f32::from(gap), Instant::now());
    }

    fn retarget(&mut self, gap: f32, now: Instant) {
        if !gap.is_finite() || gap == self.target {
            return;
        }
        self.reversing = (self.target - self.presented) * (gap - self.presented) < 0.;
        self.from = self.presented;
        self.target = gap;
        self.start = now;
    }

    /// Cancel any remaining travel, for example when the app disables animation.
    pub fn finish(&mut self) {
        self.from = self.target;
        self.presented = self.target;
    }

    /// Read once per render and use the same result for layout and the glass surface.
    /// Respects macOS Reduce Motion or the Linux GPUI app's motion setting.
    pub fn gap(&mut self, window: &Window, cx: &App) -> Pixels {
        if self.from == self.target {
            return self.target();
        }
        let gap = self.advance(Instant::now(), reduced_motion(cx));
        if self.from != self.target {
            window.request_animation_frame();
        }
        px(gap)
    }

    fn advance(&mut self, now: Instant, reduce_motion: bool) -> f32 {
        // Closed-form critically damped spring matching the 350 ms SwiftUI smooth fixture.
        const OMEGA: f32 = std::f32::consts::TAU / 0.35;
        let t = now.saturating_duration_since(self.start).as_secs_f32() * OMEGA;
        // A small initial velocity toward the new target closes the measured reversal
        // delay without shifting the starting position or speeding up the whole spring.
        let slope = if self.reversing { 0.84 } else { 1. };
        let remaining = (self.from - self.target) * (1. + slope * t) * (-t).exp();
        if reduce_motion || remaining.abs() < 0.02 {
            self.finish();
        } else {
            self.presented = self.target + remaining;
        }
        self.presented
    }
}

pub(crate) fn reduced_motion(_cx: &App) -> bool {
    #[cfg(gpui_accesskit)]
    return _cx.reduce_motion();
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    unsafe {
        unsafe extern "C" {
            fn gpg_reduce_motion() -> bool;
        }
        gpg_reduce_motion()
    }
    #[cfg(not(any(target_os = "macos", gpui_accesskit)))]
    false
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    #[test]
    fn reversal_starts_at_the_last_layout_and_reduced_motion_finishes_immediately() {
        let mut motion = GlassPairMotion::new(px(32.));
        let start = motion.start;
        motion.retarget(4., start);
        let turn = start + Duration::from_millis(140);
        let gap = motion.advance(turn, false);
        assert!((11. ..13.).contains(&gap));
        let reversal = turn + Duration::from_millis(8);
        motion.retarget(32., reversal);
        assert!((motion.advance(reversal, false) - gap).abs() < 0.001);
        assert!(motion.advance(reversal + Duration::from_millis(40), false) > gap);
        assert_eq!(
            motion.advance(reversal + Duration::from_secs(1), false),
            32.
        );
        motion.retarget(4., reversal + Duration::from_secs(2));
        assert_eq!(motion.advance(reversal + Duration::from_secs(2), true), 4.);
        assert_eq!(motion.from, motion.target);
    }
}
