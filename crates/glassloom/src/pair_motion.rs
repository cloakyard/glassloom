//! Time-based motion for two toolbar controls sharing the same gap.
use gpui::{App, Pixels, Window, px};
use std::time::Instant;

/// The layout gap of a horizontal pair. Store one instance in the owning view.
/// An interruption starts at the last gap handed to the layout. Repeated
/// commands in the same direction carry the current speed into the next move.
pub struct GlassPairMotion {
    target: f32,
    from: f32,
    presented: f32,
    slope: f32,
    // Signed derivative of the presented gap with respect to t = omega * seconds.
    speed: f32,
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
            slope: 1.,
            speed: 0.,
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
        let distance = gap - self.presented;
        // Match the measured return impulse only on a turn. For a repeated
        // step keep the presented velocity, capped at omega * distance so a
        // close destination cannot be crossed. No intermediate paint means
        // no new momentum, even if several commands arrive in one frame.
        self.slope = if distance == 0. {
            self.speed = 0.;
            1.
        } else if self.speed * distance < 0. {
            0.84
        } else {
            1. - (self.speed / distance).min(1.)
        };
        self.from = self.presented;
        self.target = gap;
        self.start = now;
    }

    /// Cancel any remaining travel, for example when the app disables animation.
    pub fn finish(&mut self) {
        self.from = self.target;
        self.presented = self.target;
        self.speed = 0.;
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
        let decay = (-t).exp();
        let scaled = self.slope * t;
        let remaining = (self.from - self.target) * (1. + scaled) * decay;
        if reduce_motion || remaining.abs() < 0.02 {
            self.finish();
        } else {
            self.presented = self.target + remaining;
            self.speed = (self.target - self.from) * (1. - self.slope + scaled) * decay;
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
    fn repeated_steps_preserve_layout_velocity_without_overshooting_a_near_target() {
        for direction in [-1., 1.] {
            let mut motion = GlassPairMotion::new(px(32.));
            let start = motion.start;
            motion.retarget(32. + 14. * direction, start);
            let step = start + Duration::from_millis(56);
            let dt = Duration::from_micros(100);
            let before = motion.advance(step - dt, false);
            let at = motion.advance(step, false);
            // An unpainted command between frames must not invent a reversal.
            motion.retarget(32., step);
            motion.retarget(32. + 28. * direction, step);
            assert!((motion.advance(step, false) - at).abs() < 0.00001);
            let after = motion.advance(step + dt, false);
            let incoming = (at - before) / dt.as_secs_f32();
            let outgoing = (after - at) / dt.as_secs_f32();
            assert!(incoming * direction > 90.);
            assert!((outgoing - incoming).abs() < 1.);

            let close = after + 0.5 * direction;
            motion.retarget(close, step + dt);
            let mut last = after;
            for ms in 1..=500 {
                let gap = motion.advance(step + Duration::from_millis(ms), false);
                assert!((gap - last) * direction >= 0.);
                assert!((close - gap) * direction >= 0.);
                last = gap;
            }
            assert_eq!(last, close);
            assert_eq!(motion.speed, 0.);
        }
    }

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
