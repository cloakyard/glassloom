// A confirmation belongs to one rendered scene in one window. The callback
// holds only this small receipt, never the renderer, view or drawable.
use std::sync::{
    Arc,
    atomic::{AtomicBool, Ordering},
};

#[derive(Clone, Default)]
pub(crate) struct Presentation(Arc<AtomicBool>);

impl Presentation {
    pub(crate) fn presented(&self, seconds: f64) {
        // Metal reports zero for a drawable it did not display. Some virtual
        // devices never report a time. Both retain GPUI's normal fallback.
        if seconds.is_finite() && seconds > 0. {
            self.0.store(true, Ordering::Relaxed);
        }
    }

    pub(crate) fn confirmed(&self) -> bool {
        self.0.load(Ordering::Relaxed)
    }
}

#[derive(Default)]
enum Tracking {
    #[default]
    Idle,
    Requested,
    Drawing,
    Submitted(Presentation),
}

#[derive(Default)]
pub(crate) struct Pacing {
    current: Option<Presentation>,
    tracking: Tracking,
}

impl Pacing {
    pub(crate) fn set_enabled(&mut self, enabled: bool) {
        if self.enabled() != enabled {
            self.cancel_tracking();
            self.current = enabled.then(Presentation::default);
        }
    }

    pub(crate) fn enabled(&self) -> bool {
        self.current.is_some()
    }

    pub(crate) fn invalidate(&mut self) {
        if let Some(current) = self.current.as_mut() {
            // Reuse the allocation only if no outstanding callback owns it.
            // A late callback for the old layer or image cannot retire this one.
            if let Some(bit) = Arc::get_mut(&mut current.0) {
                *bit.get_mut() = false;
            } else {
                *current = Presentation::default();
            }
        }
    }

    pub(crate) fn should_repeat(&self) -> bool {
        !self.current.as_ref().is_some_and(Presentation::confirmed)
    }

    pub(crate) fn receipt(&mut self) -> Option<Presentation> {
        // Only a successful encode can install a presentation callback.
        if matches!(self.tracking, Tracking::Drawing) {
            let frame = Presentation::default();
            self.tracking = Tracking::Submitted(frame.clone());
            return Some(frame);
        }
        self.current.clone()
    }

    /// Merge successive input notifications into one main-queue wakeup.
    pub(crate) fn request_tracking(&mut self) -> bool {
        // Do not enqueue another early draw while both slots may be busy.
        // A subsequent input still dirties the window for its regular tick.
        if self.enabled()
            || matches!(self.tracking, Tracking::Requested | Tracking::Drawing)
            || matches!(&self.tracking, Tracking::Submitted(frame) if !frame.confirmed())
        {
            return false;
        }
        self.tracking = Tracking::Requested;
        true
    }

    /// A two-drawable window can block waiting for the early frame to
    /// present. Coalesce only the very next animation tick while it is
    /// outstanding. A lost presentation callback cannot stall the window.
    pub(crate) fn advanced_tick(&mut self) -> bool {
        match std::mem::take(&mut self.tracking) {
            Tracking::Requested => {
                self.tracking = Tracking::Drawing;
                false
            }
            Tracking::Submitted(frame) => !frame.confirmed(),
            Tracking::Idle | Tracking::Drawing => false,
        }
    }

    pub(crate) fn cancel_tracking(&mut self) {
        self.tracking = Tracking::Idle;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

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
