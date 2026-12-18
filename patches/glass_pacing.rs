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
pub(crate) struct Pacing {
    current: Option<Presentation>,
}

impl Pacing {
    pub(crate) fn set_enabled(&mut self, enabled: bool) {
        if self.enabled() != enabled {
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

    pub(crate) fn receipt(&self) -> Option<Presentation> {
        self.current.clone()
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
}
