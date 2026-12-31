// A confirmation belongs to one rendered scene in one window. The callback
// holds only this small receipt, never the renderer, view or drawable.
use std::sync::{
    Arc,
    atomic::{AtomicU8, Ordering},
};
use std::time::{Duration, Instant};

#[derive(Clone, Default)]
pub(crate) struct Presentation(Arc<AtomicU8>);

impl Presentation {
    // The zero-initialized receipt can be shared by multiple attempts at
    // one unchanged scene. A late skip must never erase a successful draw.
    const PENDING: u8 = 0;
    const SKIPPED: u8 = 1;
    const SHOWN: u8 = 2;

    pub(crate) fn presented(&self, seconds: f64) {
        // Metal reports zero for a drawable it did not display. Some virtual
        // devices never report a time. Both retain GPUI's normal fallback.
        if seconds.is_finite() && seconds > 0. {
            self.0.store(Self::SHOWN, Ordering::Relaxed);
        } else {
            let _ = self.0.compare_exchange(
                Self::PENDING,
                Self::SKIPPED,
                Ordering::Relaxed,
                Ordering::Relaxed,
            );
        }
    }

    pub(crate) fn confirmed(&self) -> bool {
        self.0.load(Ordering::Relaxed) == Self::SHOWN
    }

    fn pending(&self) -> bool {
        self.0.load(Ordering::Relaxed) == Self::PENDING
    }

    fn skipped(&self) -> bool {
        self.0.load(Ordering::Relaxed) == Self::SKIPPED
    }

    // A repeat can replace a skipped drawable for the same scene. Keep
    // the receipt so a late success still counts, and never erase one.
    fn begin_retry(&self) -> bool {
        self.0
            .compare_exchange(
                Self::SKIPPED,
                Self::PENDING,
                Ordering::Relaxed,
                Ordering::Relaxed,
            )
            .is_ok()
    }
}

#[derive(Default)]
enum Tracking {
    #[default]
    Idle,
    Requested,
    Drawing,
    Submitted {
        frame: Presentation,
        ticks: u8,
    },
    Ordered,
    OrderedDraw,
}

#[derive(Default)]
pub(crate) struct Pacing {
    current: Option<Presentation>,
    // The first speculative idle draw and an ordered input draw both
    // need confirmation for just the current, unchanged scene.
    scene: Option<Presentation>,
    idle_refresh: Option<Instant>,
    // Zero between animation runs. A successful first submission can
    // suppress this many speculative ticks while its receipt is pending.
    animation_grace: u8,
    tracking: Tracking,
    // Counts speculative redraw opportunities, independent of animation ticks.
    defer_repeats: u8,
    idle_grace: u8,
    retrying: bool,
    clear_attempts: u8,
    active_repeat: bool,
}

impl Pacing {
    pub(crate) fn background_changed(&mut self) {
        self.invalidate();
        // The retained drawable still has the previous clear alpha. After
        // GPUI's boost ends, reserve one draw and at most one retry.
        self.clear_attempts = 2;
    }

    pub(crate) fn clear_pending(&self) -> bool {
        self.clear_attempts != 0
    }

    pub(crate) fn submission_failed(&mut self) {
        self.animation_grace = 0;
        self.clear_attempts = self.clear_attempts.saturating_sub(1);
    }

    pub(crate) fn set_enabled(&mut self, enabled: bool) {
        if self.enabled() != enabled {
            self.cancel_tracking();
            self.current = enabled.then(Presentation::default);
        }
    }

    pub(crate) fn enabled(&self) -> bool {
        self.current.is_some()
    }

    fn reset_repeats(&mut self) {
        self.animation_grace = 0;
        self.active_repeat = false;
        self.scene = None;
        self.idle_refresh = None;
        self.idle_grace = 0;
        self.retrying = false;
        self.defer_repeats = 0;
    }

    pub(crate) fn invalidate(&mut self) {
        self.reset_repeats();
        // A dirty redraw supersedes any receipt from the previous scene.
        if matches!(self.tracking, Tracking::Submitted { .. }) {
            self.tracking = Tracking::Idle;
        }
        if let Some(current) = self.current.as_mut() {
            // Reuse the allocation only if no outstanding callback owns it.
            // A late callback for the old layer or image cannot retire this one.
            if let Some(state) = Arc::get_mut(&mut current.0) {
                *state.get_mut() = Presentation::PENDING;
            } else {
                *current = Presentation::default();
            }
        }
    }

    /// Between animation steps a faster display may ask for the same scene.
    /// Track the original submission instead of drawing a copy to confirm it.
    /// Only receipt() arms the grace period, after successful encoding.
    pub(crate) fn invalidate_animation(&mut self, grace: u8) {
        debug_assert!(grace > 0);
        let continuous = self.animation_grace > 0;
        self.invalidate();
        if !self.enabled() && matches!(self.tracking, Tracking::Idle) {
            // At full refresh rate every scene replaces the last one before
            // its receipt can avoid a redraw. Track the first scene and
            // resume tracking as soon as the display asks for a repeat.
            self.animation_grace = grace;
            if !continuous {
                self.begin_idle(Instant::now());
            }
        }
    }

    fn begin_idle(&mut self, now: Instant) {
        self.active_repeat = false;
        self.scene.get_or_insert_with(Presentation::default);
        self.idle_refresh = Some(now + Duration::from_millis(850));
    }

    /// Recheck the reserve when the repeat actually arrives. A slow display
    /// can cross the cutoff even if the original draw was eligible to wait.
    pub(crate) fn end_short_wait(&mut self) {
        if self.animation_grace == 1 {
            self.idle_grace = 0;
        }
    }

    /// Keep retrying idle scenes until a submission reaches the display.
    /// Input without a visual change does not invalidate that proof.
    pub(crate) fn repeat_allowed(&mut self, idle: bool) -> bool {
        self.repeat_at(idle, Instant::now)
    }

    fn repeat_at(&mut self, idle: bool, now: impl Fn() -> Instant) -> bool {
        self.animation_grace = 0;
        // Input can keep the same pixels for seconds. Reserve the late
        // refresh from the first quiet tick, keeping any proof of display.
        if idle && self.active_repeat {
            self.begin_idle(now());
        } else if idle
            && matches!(self.tracking, Tracking::Idle)
            && let Some(due) = self.idle_refresh
            && now() >= due
        {
            // Keep one opportunity near the end of GPUI's existing
            // one-second boost. Otherwise a long pause can cost the
            // first few positions on return. Never start a timer or
            // extend that boost, even on a skipped presentation.
            self.idle_refresh = None;
            return true;
        }
        // A replacement can straddle the 50 ms boundary between active
        // and idle. Wait for it on either side, even if another display
        // tick arrives before Metal reports the result. A second skip
        // releases the guard immediately. Missing callbacks cost at most
        // three speculative refreshes per attempt.
        if self.idle_grace > 0
            && (idle || self.retrying)
            && self.scene.as_ref().is_some_and(Presentation::pending)
        {
            self.idle_grace -= 1;
            return false;
        }
        // After 50 ms without input, retain the original two-opportunity
        // fallback even if an ordered presentation callback never arrives.
        if idle && self.defer_repeats == 1 {
            self.defer_repeats = 0;
        }
        if !self.should_repeat() {
            return false;
        }
        if !self.enabled() && self.scene.is_none() {
            // A 60 Hz producer on a 120 Hz display can repeat once per change.
            // Only track a second unchanged draw. Keep drawing during input
            // until Metal confirms this exact scene, and retain the late boost.
            if idle {
                self.begin_idle(now());
            } else if self.active_repeat {
                self.scene = Some(Presentation::default());
            } else {
                self.active_repeat = true;
            }
        }
        true
    }

    fn should_repeat(&mut self) -> bool {
        // An explicit callback can schedule input without dirtying this
        // scene. Reserve the following ticks for those changes.
        // Dirty draws and explicit presentation never pass through here.
        if matches!(self.tracking, Tracking::Ordered | Tracking::OrderedDraw) {
            return false;
        }
        if self.defer_repeats > 0 {
            self.defer_repeats -= 1;
            // While a wheel event is queued, an explicit frame callback
            // can still ask for a copy of the previous scene. Reserve one
            // more opportunity for its receipt, without delaying the next
            // input. Known skips can still retry on the second opportunity.
            if self.defer_repeats == 2 || !self.scene.as_ref().is_some_and(Presentation::skipped) {
                return false;
            }
            self.defer_repeats = 0;
        }
        !self
            .current
            .as_ref()
            .or(self.scene.as_ref())
            .is_some_and(Presentation::confirmed)
    }

    pub(crate) fn receipt(&mut self) -> Option<Presentation> {
        // Every successfully encoded scene contains the current clear,
        // including ordinary dirty frames without presentation tracing.
        self.clear_attempts = 0;
        // A callback belongs only to this successful input draw. The
        // ordered path holds animation notifications for at most two ticks.
        let ticks = match self.tracking {
            Tracking::Drawing => 1,
            Tracking::OrderedDraw => {
                self.defer_repeats = 3;
                2
            }
            _ => {
                // An acquisition failure has no drawable to wait for.
                if let Some(scene) = &self.scene
                    && (self.active_repeat || self.idle_refresh.is_some())
                {
                    self.retrying = scene.begin_retry();
                    // A retry shares the receipt but restores the standard grace.
                    self.idle_grace = match self.animation_grace {
                        0 => 3,
                        ticks => ticks,
                    };
                }
                return self.current.as_ref().or(self.scene.as_ref()).cloned();
            }
        };
        let frame = Presentation::default();
        if matches!(self.tracking, Tracking::OrderedDraw) {
            self.scene = Some(frame.clone());
            // Match the standard idle opportunity (50 ms quiet + 850 ms).
            self.idle_refresh = Some(Instant::now() + Duration::from_millis(900));
        }
        self.tracking = Tracking::Submitted {
            frame: frame.clone(),
            ticks,
        };
        Some(frame)
    }

    /// Merge input only until the asynchronous wake at either depth.
    /// The normal display callback consumes the latest dirty scene.
    pub(crate) fn request_ordered(&mut self) -> bool {
        if self.enabled() || matches!(self.tracking, Tracking::Ordered) {
            return false;
        }
        // Both hints use the same dispatch source. Keep the most recent
        // choice of guard without signaling an already pending wake again.
        let wake = !matches!(self.tracking, Tracking::Requested);
        self.tracking = Tracking::Ordered;
        wake
    }

    /// Merge successive input notifications into one main-queue wakeup.
    pub(crate) fn request_tracking(&mut self) -> bool {
        // Do not enqueue another early draw while both slots may be busy.
        // A subsequent input still dirties the window for its regular tick.
        if self.enabled()
            || matches!(self.tracking, Tracking::Requested | Tracking::Drawing)
            || matches!(&self.tracking, Tracking::Submitted { frame, .. } if !frame.confirmed())
        {
            return false;
        }
        let wake = !matches!(self.tracking, Tracking::Ordered);
        self.reset_repeats();
        self.tracking = Tracking::Requested;
        wake
    }

    /// Hold animation-only ticks while a fresh input frame is in flight.
    /// Dirty changes and required presentation bypass this in Window.
    /// A missing callback costs at most one tick for smooth tracking or
    /// two for ordered input. Further ordered input wakes immediately.
    pub(crate) fn advanced_tick(&mut self) -> bool {
        match std::mem::take(&mut self.tracking) {
            Tracking::Requested => {
                self.tracking = Tracking::Drawing;
                false
            }
            Tracking::Submitted { frame, ticks } => {
                if frame.confirmed() {
                    return false;
                }
                if ticks > 1 {
                    self.tracking = Tracking::Submitted {
                        frame,
                        ticks: ticks - 1,
                    };
                }
                true
            }
            Tracking::Ordered => {
                self.tracking = Tracking::OrderedDraw;
                false
            }
            Tracking::Idle | Tracking::Drawing | Tracking::OrderedDraw => false,
        }
    }

    pub(crate) fn cancel_tracking(&mut self) {
        self.reset_repeats();
        self.tracking = Tracking::Idle;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn full_rate_animation_rearms_on_the_first_repeat() {
        let mut p = Pacing::default();
        p.invalidate_animation(3);
        let first = p.receipt().unwrap();
        for _ in 1..120 {
            p.invalidate_animation(3);
            assert!(p.receipt().is_none());
        }
        // Slowing or stopping can cost one speculative repeat. A delayed
        // confirmation from the first frame cannot retire the last one.
        first.presented(1.);
        assert!(p.repeat_allowed(true));
        let last = p.receipt().unwrap();
        last.presented(0.);
        assert!(p.repeat_allowed(true));
        p.receipt().unwrap().presented(2.);
        assert!(!p.repeat_allowed(true));
        for _ in 0..60 {
            p.invalidate_animation(3);
            let slow = p.receipt().unwrap();
            assert!(slow.pending());
            assert!(!p.repeat_allowed(true));
        }
    }

    #[test]
    fn ordinary_draws_failures_and_cancellation_break_the_sequence() {
        for reset in [
            Pacing::invalidate,
            Pacing::cancel_tracking,
            Pacing::submission_failed,
        ] {
            let mut p = Pacing::default();
            p.invalidate_animation(3);
            p.receipt().unwrap().presented(1.);
            p.invalidate_animation(3);
            reset(&mut p);
            p.invalidate_animation(3);
            assert!(p.receipt().unwrap().pending());
        }
    }

    #[test]
    fn animation_can_confirm_the_first_draw_between_display_ticks() {
        let mut p = Pacing::default();
        p.invalidate_animation(3);
        let first = p.receipt().unwrap();
        assert!(!p.repeat_allowed(true));
        p.invalidate_animation(3);
        let next = p.receipt().unwrap();
        first.presented(1.);
        assert!(next.pending());
        assert!(!p.repeat_allowed(true));
        next.presented(2.);
        assert!(!p.repeat_allowed(true));
        assert!(p.repeat_at(true, || Instant::now() + Duration::from_secs(1)));
        assert!(!p.repeat_allowed(true));
        // No more animation callbacks. Standard dirty draws have no guard.
        p.invalidate();
        assert!(p.receipt().is_none());
        assert!(p.repeat_allowed(true));
    }

    #[test]
    fn failed_skipped_or_silent_animation_draws_still_recover() {
        let mut p = Pacing::default();
        p.invalidate_animation(3);
        p.submission_failed();
        assert!(p.repeat_allowed(true));
        let skipped = p.receipt().unwrap();
        skipped.presented(0.);
        assert!(p.repeat_allowed(true));
        let silent = p.receipt().unwrap();
        for _ in 0..3 {
            assert!(!p.repeat_allowed(true));
        }
        assert!(p.repeat_allowed(true));
        p.receipt().unwrap().presented(1.);
        silent.presented(0.);
        assert!(!p.repeat_allowed(true));
    }

    #[test]
    fn late_startup_waits_one_tick_and_retries_a_silent_submission() {
        let mut p = Pacing::default();
        p.invalidate_animation(1);
        let original = p.receipt().unwrap();
        assert!(!p.repeat_allowed(true));
        assert!(p.repeat_allowed(true));
        let replacement = p.receipt().unwrap();
        // Once retried, use the normal callback guard. A late success
        // can still retire the unchanged scene.
        for _ in 0..3 {
            assert!(!p.repeat_allowed(true));
        }
        original.presented(1.);
        replacement.presented(0.);
        assert!(!p.repeat_allowed(true));
    }

    #[test]
    fn late_repeat_bypasses_only_the_pending_short_wait() {
        // A 940 ms draw followed by a 973 ms tick has no second tick
        // inside the boost at 30 Hz. Allow a silent scene to retry now.
        let mut p = Pacing::default();
        p.invalidate_animation(1);
        let delayed = p.receipt().unwrap();
        p.end_short_wait();
        assert!(p.repeat_allowed(true));
        let replacement = p.receipt().unwrap();
        p.end_short_wait();
        assert!(!p.repeat_allowed(true));
        replacement.presented(0.);
        delayed.presented(1.);
        assert!(!p.repeat_allowed(true));

        // An already confirmed frame and the ordinary early guard survive.
        p.invalidate_animation(1);
        p.receipt().unwrap().presented(1.);
        p.end_short_wait();
        assert!(!p.repeat_allowed(true));
        p.invalidate_animation(3);
        let _pending = p.receipt().unwrap();
        p.end_short_wait();
        assert!(!p.repeat_allowed(true));
    }

    #[test]
    fn short_wait_never_delays_input_failure_or_known_skip() {
        let mut p = Pacing::default();
        p.invalidate_animation(1);
        let drawn = p.receipt().unwrap();
        assert!(p.repeat_allowed(false));
        p.invalidate_animation(1);
        p.submission_failed();
        assert!(p.repeat_allowed(true));
        p.invalidate_animation(1);
        let skipped = p.receipt().unwrap();
        drawn.presented(1.);
        skipped.presented(0.);
        assert!(p.repeat_allowed(true));
    }

    #[test]
    fn animation_can_cross_the_reserve_without_receipts_at_full_rate() {
        let mut p = Pacing::default();
        p.invalidate_animation(3);
        let old = p.receipt().unwrap();
        for _ in 0..5 {
            p.invalidate_animation(1);
            assert!(p.receipt().is_none());
        }
        old.presented(1.);
        assert!(p.repeat_allowed(true));
        p.receipt().unwrap().presented(2.);
        assert!(!p.repeat_allowed(true));
        p.invalidate_animation(1);
        let last = p.receipt().unwrap();
        assert!(!p.repeat_allowed(true));
        // Ordinary dirty frames at the end of the boost retain no guard.
        p.invalidate();
        assert!(p.receipt().is_none());
        last.presented(3.);
        assert!(p.repeat_allowed(true));
    }

    #[test]
    fn animation_preserves_ordered_input_and_explicit_pacing() {
        let mut p = Pacing::default();
        assert!(p.request_ordered());
        assert!(!p.advanced_tick());
        p.invalidate_animation(3);
        let ordered = p.receipt().unwrap();
        assert!(p.advanced_tick());
        assert!(p.advanced_tick());
        assert!(!p.advanced_tick());
        ordered.presented(1.);
        p.set_enabled(true);
        p.invalidate_animation(3);
        let frame = p.receipt().unwrap();
        assert!(p.scene.is_none());
        assert!(p.repeat_allowed(true));
        frame.presented(2.);
        assert!(!p.repeat_allowed(true));
    }

    #[test]
    fn a_failed_clear_retries_once_and_never_starts_an_idle_loop() {
        let mut p = Pacing::default();
        assert!(!p.clear_pending());
        p.background_changed();
        assert!(p.clear_pending());
        p.invalidate(); // Window::present invalidates before each attempt.
        p.submission_failed();
        assert!(p.clear_pending());
        p.invalidate();
        p.submission_failed();
        for _ in 0..120 {
            assert!(!p.clear_pending());
            p.submission_failed();
        }
    }

    #[test]
    fn a_successful_encode_retires_the_latest_clear_even_without_tracing() {
        for failed_first in [false, true] {
            let mut p = Pacing::default();
            p.background_changed();
            p.submission_failed();
            p.background_changed(); // Supersede the old clear, reset its budget.
            if failed_first {
                p.submission_failed();
            }
            assert!(p.clear_pending());
            p.invalidate();
            assert!(p.receipt().is_none());
            assert!(!p.clear_pending());
        }
    }

    #[test]
    fn missing_idle_receipt_allows_a_retry_after_three_ticks() {
        let mut p = Pacing::default();
        let start = Instant::now();
        let idle = |p: &mut Pacing| p.repeat_at(true, || start);
        assert!(idle(&mut p));
        // No receipt was taken, for example because acquisition failed.
        assert!(idle(&mut p));
        let initial = p.receipt().unwrap();
        for _ in 0..2 {
            for _ in 0..3 {
                assert!(!idle(&mut p));
            }
            assert!(idle(&mut p));
            assert!(p.receipt().unwrap().pending());
        }
        initial.presented(0.);
        assert!(idle(&mut p));
        let retry = p.receipt().unwrap();
        retry.presented(1.);
        initial.presented(0.);
        assert!(!idle(&mut p));
        assert!(initial.confirmed());
    }

    #[test]
    fn active_repeats_wait_for_confirmation_and_keep_the_late_refresh() {
        let mut p = Pacing::default();
        let t = Instant::now();
        assert!(p.repeat_at(false, || panic!("no clock on the first repeat")));
        assert!(p.receipt().is_none());
        assert!(p.repeat_at(false, || panic!("still receiving input")));
        let first = p.receipt().unwrap();
        assert!(p.repeat_at(false, || t));
        let later = p.receipt().unwrap();
        first.presented(1.);
        later.presented(0.);
        let quiet = t + Duration::from_secs(3);
        assert!(!p.repeat_at(false, || quiet - Duration::from_millis(10)));
        assert!(!p.repeat_at(true, || quiet));
        assert!(!p.repeat_at(true, || quiet + Duration::from_millis(849)));
        assert!(p.repeat_at(true, || quiet + Duration::from_millis(850)));
        assert!(!p.repeat_at(true, || quiet + Duration::from_secs(1)));
    }

    #[test]
    fn skipped_active_repeats_retry_and_late_success_cannot_retire_a_change() {
        let mut p = Pacing::default();
        for _ in 0..2 {
            assert!(p.repeat_allowed(false));
            assert!(p.receipt().is_none());
            assert!(p.repeat_allowed(false));
            p.receipt().unwrap().presented(0.);
            assert!(p.repeat_allowed(false));
            let retry = p.receipt().unwrap();
            p.invalidate();
            retry.presented(1.);
        }
    }

    #[test]
    fn quiet_ticks_do_not_suppress_input_or_the_last_refresh() {
        let mut p = Pacing::default();
        let start = Instant::now();
        assert!(p.repeat_at(true, || start));
        let initial = p.receipt().unwrap();
        assert!(!p.repeat_at(true, || start));
        assert!(p.repeat_at(false, || start));
        assert!(p.repeat_at(true, || start + Duration::from_millis(850)));
        p.invalidate();
        assert!(p.repeat_at(true, || start));
        let replacement = p.receipt().unwrap();
        initial.presented(1.);
        assert!(replacement.pending());
        assert!(p.request_ordered());
        assert!(!p.advanced_tick());
        p.invalidate();
        let input = p.receipt().unwrap();
        assert_eq!(p.idle_grace, 0);
        replacement.presented(1.);
        assert!(input.pending());
        assert!(p.advanced_tick());
        assert!(p.advanced_tick());
        assert!(!p.advanced_tick());
        assert!(!p.repeat_at(true, || start));
        assert!(!p.repeat_at(true, || start));
        assert!(p.repeat_at(true, || start));
    }

    #[test]
    fn startup_keeps_retrying_until_this_scene_is_shown() {
        let mut p = Pacing::default();
        assert!(p.repeat_allowed(true));
        let initial = p.receipt().unwrap();
        for time in [0., -1., f64::NAN, f64::INFINITY] {
            initial.presented(time);
            assert!(p.repeat_allowed(true));
        }
        p.invalidate();
        assert!(p.repeat_allowed(true));
        initial.presented(1.);
        assert!(p.repeat_allowed(true));
        p.receipt().unwrap().presented(2.);
        assert!(!p.repeat_allowed(true));
        // Moving the pointer on unchanged content keeps the receipt.
        assert!(!p.repeat_allowed(false));
        p.invalidate(); // A hover change must render normally.
        assert!(p.repeat_allowed(false));
        assert!(p.receipt().is_none());
    }

    #[test]
    fn one_last_refresh_stays_inside_the_existing_idle_budget() {
        let mut p = Pacing::default();
        let start = Instant::now();
        let late = || start + Duration::from_millis(850);
        assert!(p.repeat_at(true, || start));
        p.receipt().unwrap().presented(1.);
        assert!(!p.repeat_at(true, || start + Duration::from_millis(849)));
        assert!(!p.repeat_at(false, late));
        assert!(p.repeat_at(true, late));
        p.receipt().unwrap().presented(0.);
        assert!(!p.repeat_at(true, late));
        assert!(!p.repeat_at(true, || start + Duration::from_secs(2)));

        p.invalidate();
        assert!(p.repeat_at(true, || start));
        p.receipt().unwrap().presented(2.);
        assert!(p.request_ordered());
        assert!(!p.repeat_at(true, late));
        assert!(!p.advanced_tick());
        p.invalidate();
        p.receipt().unwrap().presented(3.);
        assert!(!p.advanced_tick());
        for _ in 0..10 {
            assert!(!p.repeat_at(true, late));
        }
        p.set_enabled(true);
        p.receipt().unwrap().presented(4.);
        assert!(!p.repeat_at(true, late));
    }

    #[test]
    fn ordered_input_gets_one_late_refresh_only_for_the_same_idle_scene() {
        let mut p = Pacing::default();
        assert!(p.request_ordered());
        assert!(!p.advanced_tick());
        p.invalidate();
        let start = Instant::now();
        p.receipt().unwrap().presented(1.);
        let due = p.idle_refresh.unwrap();
        assert!(due >= start + Duration::from_millis(900));
        assert!(due <= Instant::now() + Duration::from_millis(900));
        assert!(!p.advanced_tick());
        for _ in 0..3 {
            assert!(!p.repeat_at(true, || due - Duration::from_millis(1)));
        }
        assert!(!p.repeat_at(false, || due));
        assert!(p.repeat_at(true, || due));
        p.receipt().unwrap().presented(0.);
        assert!(!p.repeat_at(true, || due + Duration::from_millis(50)));

        assert!(p.request_ordered());
        assert!(!p.advanced_tick());
        p.invalidate();
        p.receipt().unwrap().presented(2.);
        let next = p.idle_refresh.unwrap();
        assert!(!p.advanced_tick());
        assert!(p.request_ordered());
        assert!(!p.repeat_at(true, || next));
        p.invalidate();
        assert!(p.idle_refresh.is_none());
    }

    #[test]
    fn idle_after_animation_needs_its_own_confirmation() {
        let mut p = Pacing::default();
        assert!(p.request_ordered());
        assert!(!p.advanced_tick());
        p.invalidate();
        let input = p.receipt().unwrap();

        // While animating, each changed scene is eligible for a repeat.
        for _ in 0..12 {
            p.invalidate();
            assert!(p.receipt().is_none());
            assert!(p.repeat_allowed(false));
            assert!(p.receipt().is_none());
        }

        assert!(p.repeat_allowed(true));
        let settled = p.receipt().unwrap();
        input.presented(1.);
        settled.presented(0.);
        assert!(p.repeat_allowed(false));
        assert!(p.repeat_allowed(true));
        p.receipt().unwrap().presented(2.);
        for _ in 0..120 {
            assert!(!p.repeat_allowed(true));
            assert!(!p.repeat_allowed(false));
        }
        p.invalidate();
        assert!(p.repeat_allowed(true));
        settled.presented(3.);
        assert!(p.repeat_allowed(true));
    }

    #[test]
    fn startup_receipt_cannot_acknowledge_ordered_input() {
        let mut p = Pacing::default();
        assert!(p.repeat_allowed(true));
        let initial = p.receipt().unwrap();
        assert!(p.request_ordered());
        assert!(!p.repeat_allowed(false));
        assert!(!p.advanced_tick());
        p.invalidate();
        let input = p.receipt().unwrap();
        initial.presented(1.);
        for _ in 0..3 {
            assert!(!p.repeat_allowed(false));
        }
        assert!(p.repeat_allowed(false));
        input.presented(2.);
        assert!(!p.repeat_allowed(false));
    }

    #[test]
    fn startup_preserves_the_explicit_redraw_policy_and_cancellation() {
        let mut p = Pacing::default();
        assert!(p.repeat_allowed(true));
        p.receipt().unwrap().presented(1.);
        p.cancel_tracking();
        assert!(p.repeat_allowed(true));
        let previous = p.receipt().unwrap();
        p.set_enabled(true);
        previous.presented(2.);
        assert!(p.repeat_allowed(true));
        p.receipt().unwrap().presented(3.);
        assert!(!p.repeat_allowed(true));
        assert!(!p.repeat_allowed(false));
        p.set_enabled(false);
        assert!(p.repeat_allowed(false));
    }

    #[test]
    fn slider_and_host_share_a_wake_but_keep_the_last_guard() {
        for ordered_last in [true, false] {
            let mut p = Pacing::default();
            if ordered_last {
                assert!(p.request_tracking());
                assert!(!p.request_ordered());
            } else {
                assert!(p.request_ordered());
                assert!(!p.request_tracking());
            }
            assert!(!p.advanced_tick());
            p.invalidate();
            let _pending = p.receipt().unwrap();
            assert!(p.advanced_tick());
            assert_eq!(p.advanced_tick(), ordered_last);
            assert!(!p.advanced_tick());
            assert!(p.request_tracking());
            assert!(!p.request_ordered());
            p.cancel_tracking();
            assert!(p.request_ordered());
        }
    }

    #[test]
    fn input_merges_only_until_the_next_wake() {
        let mut pacing = Pacing::default();
        assert!(pacing.request_ordered());
        assert!(!pacing.request_ordered());
        assert!(!pacing.advanced_tick());
        pacing.invalidate();
        let first = pacing.receipt().unwrap();
        // A second input must not wait for the first drawable.
        assert!(pacing.request_ordered());
        assert!(!pacing.advanced_tick());
        pacing.invalidate();
        let second = pacing.receipt().unwrap();
        first.presented(1.);
        assert!(pacing.advanced_tick());
        second.presented(2.);
        assert!(!pacing.advanced_tick());
        assert!(!pacing.should_repeat());
        assert!(!pacing.should_repeat());
        assert!(!pacing.should_repeat());
        pacing.invalidate();
        assert!(pacing.should_repeat());
    }

    #[test]
    fn explicit_callbacks_can_run_without_replaying_the_old_scene() {
        let mut p = Pacing::default();
        for _ in 0..120 {
            assert!(p.request_ordered());
            assert!(!p.advanced_tick());
            p.invalidate();
            let _receipt = p.receipt().unwrap();
            for _ in 0..2 {
                // Window still runs a queued on_next_frame callback when
                // animation-only notifications could have been held.
                assert!(p.advanced_tick());
                assert!(!p.should_repeat());
            }
        }
        assert!(!p.advanced_tick());
        assert!(!p.repeat_allowed(false));
        assert!(p.repeat_allowed(false));
    }

    #[test]
    fn ordered_repeat_grace_never_holds_the_next_input_or_idle_recovery() {
        for (idle, skipped, allow) in [
            (false, false, false),
            (false, true, true),
            (true, false, true),
            (true, true, true),
        ] {
            let mut p = Pacing::default();
            assert!(p.request_ordered());
            assert!(!p.advanced_tick());
            p.invalidate();
            let previous = p.receipt().unwrap();
            for _ in 0..2 {
                assert!(p.advanced_tick());
                assert!(!p.repeat_allowed(false));
            }
            // An explicit callback queued another wheel event. Its handler
            // has yet to run and there is no new dirty scene to draw.
            assert!(!p.advanced_tick());
            if skipped {
                previous.presented(0.);
            }
            assert_eq!(p.repeat_allowed(idle), allow);
            assert!(p.request_ordered());
            assert!(!p.advanced_tick());
            p.invalidate();
            let next = p.receipt().unwrap();
            previous.presented(1.);
            assert!(next.pending());
            next.presented(1.);
            assert!(!p.advanced_tick());
            assert!(!p.repeat_allowed(false));
        }
    }

    #[test]
    fn retries_can_confirm_only_the_unchanged_input_scene() {
        for time in [
            None,
            Some(0.),
            Some(-1.),
            Some(f64::NAN),
            Some(f64::INFINITY),
        ] {
            let mut p = Pacing::default();
            assert!(p.request_ordered());
            assert!(!p.advanced_tick());
            p.invalidate();
            let first = p.receipt().unwrap();
            if let Some(time) = time {
                first.presented(time);
            }
            for _ in 0..2 {
                assert!(p.advanced_tick());
            }
            assert!(!p.should_repeat());
            if time.is_none() {
                assert!(!p.repeat_allowed(false));
                assert!(!p.repeat_allowed(false));
            }
            assert!(p.should_repeat());
            let retry = p.receipt().unwrap();
            retry.presented(1.);
            first.presented(0.);
            for _ in 0..120 {
                assert!(!p.advanced_tick());
                assert!(!p.should_repeat());
            }
            p.invalidate();
            first.presented(2.);
            assert!(p.should_repeat());
            assert!(p.receipt().is_none());
        }
    }

    #[test]
    fn skipped_input_retries_on_the_second_eligible_opportunity() {
        // An explicit callback can share a guarded tick. Without one,
        // GPUI returns before asking whether to repeat the current scene.
        for explicit in [false, true] {
            for skip in 1..=4 {
                let mut p = Pacing::default();
                assert!(p.request_ordered());
                assert!(!p.advanced_tick());
                p.invalidate();
                let input = p.receipt().unwrap();
                let retry = skip.max(if explicit { 2 } else { 4 });
                for tick in 1..=retry {
                    if tick == skip {
                        input.presented(0.);
                    }
                    let held = p.advanced_tick();
                    assert_eq!(held, tick <= 2);
                    if !held || explicit {
                        assert_eq!(p.repeat_allowed(false), tick == retry);
                    }
                }
                let next = p.receipt().unwrap();
                assert!(next.pending());
                next.presented(1.);
                assert!(!p.repeat_allowed(true));
            }
        }
    }

    fn skipped_input() -> (Pacing, Presentation) {
        let mut p = Pacing::default();
        assert!(p.request_ordered());
        assert!(!p.advanced_tick());
        p.invalidate();
        let initial = p.receipt().unwrap();
        initial.presented(0.);
        assert!(p.advanced_tick());
        assert!(p.advanced_tick());
        assert!(!p.advanced_tick());
        assert!(!p.repeat_allowed(false));
        assert!(p.repeat_allowed(false));
        (p, initial)
    }

    #[test]
    fn a_pending_retry_spans_the_active_idle_boundary() {
        for active in 0..=3 {
            let (mut p, initial) = skipped_input();
            let replacement = p.receipt().unwrap();
            assert!(initial.pending() && replacement.pending());
            for tick in 0..3 {
                assert!(!p.repeat_allowed(tick >= active));
            }
            assert!(p.repeat_allowed(true)); // Lost callback.
            let next = p.receipt().unwrap();
            replacement.presented(1.);
            next.presented(0.);
            assert!(initial.confirmed());
            assert!(!p.repeat_allowed(false));
            assert!(!p.repeat_allowed(true));
        }
    }

    #[test]
    fn failures_and_skips_keep_the_next_attempt_available() {
        let (mut p, initial) = skipped_input();
        p.submission_failed();
        assert!(initial.skipped());
        assert!(p.repeat_allowed(false));
        let replacement = p.receipt().unwrap();
        assert!(!p.repeat_allowed(false));
        replacement.presented(0.);
        assert!(p.repeat_allowed(false));
        let next = p.receipt().unwrap();
        assert!(!p.repeat_allowed(true));
        next.presented(0.);
        assert!(p.repeat_allowed(true));
        // A success between deciding to retry and encoding cannot be lost.
        replacement.presented(2.);
        assert!(p.receipt().unwrap().confirmed());
        assert!(!p.repeat_allowed(true));
    }

    #[test]
    fn recovery_never_blocks_animation_or_replacement_input() {
        let (mut p, _) = skipped_input();
        let replacement = p.receipt().unwrap();
        assert!(!p.advanced_tick());
        assert!(!p.repeat_allowed(false));
        assert!(p.request_ordered());
        assert!(!p.advanced_tick());
        p.invalidate();
        let newer = p.receipt().unwrap();
        replacement.presented(1.);
        assert!(newer.pending());
        p.invalidate();
        assert!(p.repeat_allowed(false));
    }

    #[test]
    fn changing_drawable_count_does_not_inherit_a_confirmed_input() {
        let mut p = Pacing::default();
        assert!(p.request_ordered());
        p.advanced_tick();
        p.invalidate();
        let old = p.receipt().unwrap();
        old.presented(1.);
        assert!(p.request_tracking());
        assert!(!p.advanced_tick());
        let tracked = p.receipt().unwrap();
        assert!(p.advanced_tick());
        assert!(p.should_repeat());
        tracked.presented(2.);
        assert!(p.should_repeat());
        assert!(p.receipt().is_none());
    }

    #[test]
    fn ordered_animation_resumes_on_confirmation_or_after_two_ticks() {
        for delay in 0..=2 {
            let mut p = Pacing::default();
            assert!(p.request_ordered());
            assert!(!p.advanced_tick());
            p.invalidate();
            let receipt = p.receipt().unwrap();
            receipt.presented(0.);
            for _ in 0..delay {
                assert!(p.advanced_tick());
            }
            if delay < 2 {
                receipt.presented(1.);
            }
            assert!(!p.advanced_tick());
            assert!(!p.advanced_tick());
            assert!(!p.should_repeat());
            assert_eq!(p.should_repeat(), delay == 2);
            assert_eq!(p.should_repeat(), delay == 2);
        }
    }

    #[test]
    fn a_dirty_draw_during_the_wait_releases_the_next_animation_tick() {
        let mut p = Pacing::default();
        assert!(p.request_ordered());
        assert!(!p.advanced_tick());
        p.invalidate();
        let late = p.receipt().unwrap();
        assert!(p.advanced_tick());
        p.invalidate();
        assert!(p.receipt().is_none());
        assert!(!p.advanced_tick());
        assert!(p.should_repeat());
        late.presented(1.);
        assert!(p.should_repeat());
    }

    #[test]
    fn lost_or_cancelled_wakes_never_hold_future_frames() {
        let mut p = Pacing::default();
        assert!(p.request_ordered());
        assert!(!p.advanced_tick());
        assert!(!p.should_repeat());
        // No successful draw. Resume at the next ordinary tick.
        assert!(!p.advanced_tick());
        assert!(p.should_repeat());
        for stage in 0..3 {
            assert!(p.request_ordered());
            if stage > 0 {
                p.advanced_tick();
            }
            if stage == 2 {
                p.invalidate();
                p.receipt();
            }
            p.cancel_tracking();
            assert!(p.should_repeat());
            assert!(p.receipt().is_none());
        }
    }

    #[test]
    fn a_new_scene_or_policy_ends_the_repeat_guard() {
        let mut p = Pacing::default();
        for policy in 0..3 {
            assert!(p.request_ordered());
            p.advanced_tick();
            p.invalidate();
            p.receipt();
            match policy {
                0 => p.invalidate(),
                1 => {
                    p.cancel_tracking();
                    assert!(p.request_tracking());
                    p.cancel_tracking();
                }
                _ => {
                    p.set_enabled(true);
                    assert!(!p.request_ordered());
                    assert!(p.receipt().is_some());
                }
            }
            assert!(p.should_repeat());
        }
    }

    #[test]
    fn only_an_actual_presentation_retires_the_scene() {
        let mut pacing = Pacing::default();
        assert!(pacing.should_repeat() && pacing.receipt().is_none());
        pacing.set_enabled(true);
        let receipt = pacing.receipt().unwrap();
        for time in [0., -1., f64::NAN, f64::INFINITY] {
            receipt.presented(time);
            assert!(pacing.should_repeat());
        }
        pacing.receipt().unwrap().presented(1.);
        receipt.presented(0.);
        assert!(!pacing.should_repeat());
        drop(receipt);
        pacing.invalidate();
        assert!(pacing.should_repeat());
    }

    #[test]
    fn outstanding_callbacks_cannot_retire_another_scene_or_window() {
        let mut first = Pacing::default();
        let mut second = Pacing::default();
        first.set_enabled(true);
        second.set_enabled(true);
        let previous = first.receipt().unwrap();
        first.invalidate();
        previous.presented(1.);
        assert!(first.should_repeat());
        let frame = first.receipt().unwrap();
        frame.presented(2.);
        assert!(!first.should_repeat() && second.should_repeat());
        first.set_enabled(false);
        first.set_enabled(true);
        frame.presented(3.);
        assert!(first.should_repeat());
        drop(first);
        frame.presented(4.);
        assert!(second.should_repeat());
    }

    #[test]
    fn tracking_merges_input_and_only_one_unconfirmed_animation_tick() {
        let mut pacing = Pacing::default();
        assert!(pacing.request_tracking());
        assert!(!pacing.request_tracking());
        assert!(!pacing.advanced_tick());
        let receipt = pacing.receipt().unwrap();
        receipt.presented(0.);
        assert!(pacing.advanced_tick());
        assert!(!pacing.advanced_tick());
        assert!(pacing.receipt().is_none() && pacing.should_repeat());

        assert!(pacing.request_tracking());
        assert!(!pacing.advanced_tick());
        pacing.receipt().unwrap().presented(1.);
        assert!(!pacing.advanced_tick());
    }

    #[test]
    fn a_burst_cannot_queue_another_draw_until_the_slot_is_free() {
        let mut pacing = Pacing::default();
        assert!(pacing.request_tracking());
        assert!(!pacing.advanced_tick());
        assert!(!pacing.request_tracking());
        let prior = pacing.receipt().unwrap();
        assert!(!pacing.request_tracking());
        prior.presented(1.);
        assert!(pacing.request_tracking());
        assert!(!pacing.advanced_tick());
        let _new_frame = pacing.receipt().unwrap();
        prior.presented(1.);
        assert!(pacing.advanced_tick());
        assert!(!pacing.advanced_tick());
    }

    #[test]
    fn replacing_the_link_or_switching_policies_forgets_pending_tracking() {
        let mut pacing = Pacing::default();
        assert!(pacing.request_tracking());
        pacing.cancel_tracking();
        assert!(!pacing.advanced_tick());
        assert!(pacing.receipt().is_none());

        assert!(pacing.request_tracking());
        assert!(!pacing.advanced_tick());
        let prior = pacing.receipt().unwrap();
        pacing.set_enabled(true);
        prior.presented(1.);
        assert!(pacing.should_repeat());
        assert!(!pacing.request_tracking());
        assert!(!pacing.advanced_tick());
        pacing.set_enabled(false);
        assert!(pacing.receipt().is_none());
        assert!(pacing.request_tracking());
    }

    #[test]
    fn failure_to_acquire_a_drawable_leaves_the_next_tick_available() {
        let mut pacing = Pacing::default();
        assert!(pacing.request_tracking());
        assert!(!pacing.advanced_tick());
        // No receipt was installed, for instance after next_drawable failed.
        assert!(!pacing.advanced_tick());
        assert!(pacing.receipt().is_none());
    }
}
