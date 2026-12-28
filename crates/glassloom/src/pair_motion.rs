//! Time-based motion for two toolbar controls sharing the same gap.
use crate::GlassSpring;
use gpui::{App, Pixels, Window, px};
use std::time::{Duration, Instant};

/// Reusable motion settings for a pair of toolbar controls.
/// The defaults match the SwiftUI smooth layout study.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassPairSpring {
    /// Response period. The spring can keep settling past this time.
    /// Use [Duration::ZERO] for immediate placement.
    pub duration: Duration,
    /// Fraction of the maximum non-overshooting speed to use on a turn.
    /// Zero starts a return from rest. Values are clamped to 0..=1 and
    /// non-finite inputs use the default.
    pub reversal_impulse: f32,
}

impl Default for GlassPairSpring {
    fn default() -> Self {
        Self {
            duration: GlassSpring::SMOOTH_RESPONSE,
            reversal_impulse: 0.16,
        }
    }
}

/// The layout gap of a horizontal pair. Store one instance in the owning view.
/// An interruption starts at the last gap handed to the layout. Repeated
/// commands in the same direction carry the current speed into the next move.
pub struct GlassPairMotion {
    target: f32,
    from: f32,
    presented: f32,
    response: GlassSpring,
    // Both speeds are in points per second. An unpainted retarget must
    // never overwrite the last presented velocity.
    launch: f64,
    speed: f64,
    reversal: f64,
    instant: bool,
    start: Instant,
}

impl GlassPairMotion {
    pub fn new(gap: Pixels) -> Self {
        Self::with_spring(gap, GlassPairSpring::default())
    }

    /// Create a pair with app-supplied motion. Reduce Motion still takes priority.
    pub fn with_spring(gap: Pixels, spring: GlassPairSpring) -> Self {
        let gap = f32::from(gap);
        let gap = if gap.is_finite() { gap } else { 0. };
        let impulse = if spring.reversal_impulse.is_finite() {
            spring.reversal_impulse.clamp(0., 1.)
        } else {
            GlassPairSpring::default().reversal_impulse
        };
        Self {
            target: gap,
            from: gap,
            presented: gap,
            response: GlassSpring::smooth(spring.duration),
            launch: 0.,
            speed: 0.,
            reversal: f64::from(impulse),
            instant: spring.duration.is_zero(),
            start: Instant::now(),
        }
    }

    /// Use the destination for incremental commands, including rapid repeat presses.
    pub fn target(&self) -> Pixels {
        px(self.target)
    }

    /// Hit testing during a return must use the last layout, including
    /// when another command has arrived before the next paint.
    pub(crate) fn presented(&self) -> Pixels {
        px(self.presented)
    }

    /// Start or interrupt a transition. Notify the owning view after changing the target.
    pub fn set_target(&mut self, gap: Pixels) {
        // Layout repeats the destination on every paint, including mid-flight.
        // Only a new destination needs a timestamp.
        let gap = f32::from(gap);
        if gap != self.target && gap.is_finite() {
            self.retarget(gap, Instant::now());
        }
    }

    /// A direct drag owns placement until release. Skip the clock and
    /// launch calculation for a spring that would immediately be finished.
    pub(crate) fn place(&mut self, gap: Pixels) {
        let gap = f32::from(gap);
        if gap.is_finite() {
            self.target = gap;
        }
        self.finish();
    }

    fn retarget(&mut self, gap: f32, now: Instant) {
        debug_assert!(gap.is_finite() && gap != self.target);
        if self.instant {
            self.target = gap;
            self.finish();
            return;
        }
        let distance = gap - self.presented;
        // Match the measured return impulse only on a turn. For a repeated
        // step keep the presented velocity, capped at omega * distance so a
        // close destination cannot be crossed. No intermediate paint means
        // no new momentum, even if several commands arrive in one frame.
        if distance == 0. {
            self.speed = 0.;
        }
        self.launch = self
            .response
            .launch(f64::from(distance), self.speed, self.reversal);
        self.from = self.presented;
        self.target = gap;
        self.start = now;
    }

    /// Cancel any remaining travel, for example when the app disables animation.
    pub fn finish(&mut self) {
        self.from = self.target;
        self.presented = self.target;
        self.launch = 0.;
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
        if reduce_motion {
            self.finish();
            return self.presented;
        }
        let sample = self.response.sample(
            f64::from(self.from),
            f64::from(self.target),
            self.launch,
            now.saturating_duration_since(self.start),
        );
        if (sample.value - f64::from(self.target)).abs() < 0.02 {
            self.finish();
        } else {
            self.presented = sample.value as f32;
            self.speed = sample.velocity;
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
    #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
    {
        use windows::Win32::UI::WindowsAndMessaging::{
            SPI_GETCLIENTAREAANIMATION, SystemParametersInfoW,
        };
        // SPI_GETCLIENTAREAANIMATION writes a Win32 BOOL. Read the live
        // preference so a change can also finish a running transition.
        let mut enabled = 1_i32;
        let result = unsafe {
            SystemParametersInfoW(
                SPI_GETCLIENTAREAANIMATION,
                0,
                Some(std::ptr::addr_of_mut!(enabled).cast()),
                Default::default(),
            )
        };
        result.is_ok() && enabled == 0
    }
    #[cfg(not(any(target_os = "macos", target_os = "windows", gpui_accesskit)))]
    false
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn custom_response_scales_time_and_controls_the_return_independently() {
        let start = Instant::now();
        let mut standard = GlassPairMotion::new(px(32.));
        let mut slower = GlassPairMotion::with_spring(
            px(32.),
            GlassPairSpring {
                duration: Duration::from_millis(700),
                reversal_impulse: 0.,
            },
        );
        let mut immediate = GlassPairMotion::with_spring(
            px(32.),
            GlassPairSpring {
                duration: Duration::ZERO,
                ..Default::default()
            },
        );
        for motion in [&mut standard, &mut slower, &mut immediate] {
            motion.retarget(4., start);
        }
        assert_eq!(immediate.presented, 4.);
        assert_eq!(immediate.from, immediate.target);
        let turn = start + Duration::from_millis(140);
        let later = start + Duration::from_millis(280);
        let gap = standard.advance(turn, false);
        assert!((slower.advance(later, false) - gap).abs() < 0.001);
        standard.retarget(32., turn);
        slower.retarget(32., later);
        let fast = standard.advance(turn + Duration::from_millis(40), false);
        let slow = slower.advance(later + Duration::from_millis(80), false);
        assert!(gap < slow && slow < fast);
        assert_eq!(slower.advance(later + Duration::from_millis(81), true), 32.);
    }

    #[test]
    fn repeated_layout_and_invalid_commands_preserve_the_running_clock() {
        let mut motion = GlassPairMotion::new(px(16.));
        motion.set_target(px(64.));
        let start = motion.start;
        let mut reference = GlassPairMotion::new(px(16.));
        reference.retarget(64., start);
        for (frame, gap) in [64., f32::INFINITY, f32::NEG_INFINITY, f32::NAN, 64.]
            .into_iter()
            .enumerate()
        {
            motion.set_target(px(gap));
            let now = start + Duration::from_millis(16 * (frame as u64 + 1));
            assert_eq!(motion.start, start);
            assert_eq!(motion.advance(now, false), reference.advance(now, false));
            assert_eq!(motion.speed, reference.speed);
        }
        assert!(motion.speed > 0.);
        assert_eq!(motion.advance(start + Duration::from_millis(88), true), 64.);
        assert_eq!((motion.speed, motion.launch), (0., 0.));
        assert_eq!(motion.from, motion.target);
    }

    #[test]
    fn a_direct_catch_releases_from_the_last_drag_without_stale_momentum() {
        let mut motion = GlassPairMotion::new(px(0.));
        let start = motion.start;
        motion.retarget(80., start);
        let catch = start + Duration::from_millis(64);
        let offset = motion.advance(catch, false);
        assert!((1. ..79.).contains(&offset));
        assert!(motion.speed > 0.);
        motion.retarget(0., catch);
        assert_eq!(motion.presented(), px(offset));
        motion.place(px(offset));
        motion.place(px(offset + 1.));
        assert_eq!(motion.presented(), px(offset + 1.));
        assert_eq!(motion.target(), motion.presented());
        let release = catch + Duration::from_millis(90);
        motion.retarget(80., release);
        assert_eq!(motion.advance(release, false), offset + 1.);
        assert_eq!(motion.speed, 0.);
        assert!(motion.advance(release + Duration::from_millis(16), false) > offset + 1.);
        assert_eq!(
            motion.advance(release + Duration::from_millis(32), true),
            80.
        );
    }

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
