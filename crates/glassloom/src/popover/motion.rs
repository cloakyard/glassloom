//! Opacity uses the same bounded lift and velocity handoff as interactive glass.
use super::GlassPopoverDismissal;
use std::time::Instant;

#[derive(Clone, Copy, PartialEq)]
pub(super) struct Transition {
    started: Instant,
    level: f32,
    speed: f32,
    pub(super) closing: Option<GlassPopoverDismissal>,
}

impl Transition {
    pub(super) fn open(now: Instant) -> Self {
        Self {
            started: now,
            level: 0.,
            speed: 0.,
            closing: None,
        }
    }

    pub(super) fn retarget(
        previous: Option<Self>,
        closing: Option<GlassPopoverDismissal>,
        now: Instant,
    ) -> Self {
        let (level, speed) = previous.map_or((1., 0.), |p| p.sample(now, false));
        Self {
            started: now,
            level,
            speed,
            closing,
        }
    }

    pub(super) fn sample(self, now: Instant, reduced: bool) -> (f32, f32) {
        // The SwiftUI HelpLink rises more slowly than it leaves. Keep the
        // anchor, controls and their accessibility frames fixed throughout.
        let (target, duration) = if self.closing.is_some() {
            (0., 0.135)
        } else {
            (1., 0.195)
        };
        if reduced {
            return (target, 0.);
        }
        let elapsed = now.saturating_duration_since(self.started).as_secs_f32();
        crate::spring::lift(self.level, target, self.speed, elapsed, duration)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    #[test]
    fn reversing_an_entry_carries_opacity_and_velocity_in_both_directions() {
        let start = Instant::now();
        let open = Transition::open(start);
        let escape = start + Duration::from_millis(85);
        let close = Transition::retarget(Some(open), Some(GlassPopoverDismissal::Escape), escape);
        assert_eq!(open.sample(escape, false), close.sample(escape, false));
        let again = escape + Duration::from_millis(72);
        let resume = Transition::retarget(Some(close), None, again);
        assert_eq!(resume.sample(again, false), close.sample(again, false));
        assert!(close.sample(again, false).1 < 0.);
        for ms in 0..=200 {
            let t = again + Duration::from_millis(ms);
            assert!((0. ..=1.).contains(&resume.sample(t, false).0));
        }
        assert_eq!(
            resume.sample(again + Duration::from_secs(1), false),
            (1., 0.)
        );
    }

    #[test]
    fn endpoints_finish_even_after_a_skipped_frame_or_motion_preference_change() {
        let t = Instant::now();
        let enter = Transition::open(t);
        let exit = Transition::retarget(None, Some(GlassPopoverDismissal::Outside), t);
        assert_eq!(enter.sample(t, true), (1., 0.));
        assert_eq!(exit.sample(t, true), (0., 0.));
        let frame = t + Duration::from_millis(75);
        assert!(enter.sample(frame, false).0 > 0.);
        assert!(exit.sample(frame, false).0 < 1.);
        assert_eq!(
            enter.sample(t + Duration::from_millis(195), false),
            (1., 0.)
        );
        assert_eq!(exit.sample(t + Duration::from_millis(135), false), (0., 0.));
    }
}
