use gpui::{TouchEvent, TouchId, TouchPhase, point, px};

/// A platform can reuse a slot immediately after up. GPUI needs a fresh id for
/// every gesture and all phases must go to the original surface.
pub(crate) struct Contacts<Surface, Slot = i32> {
    next: u64,
    slots: Vec<Slot>,
    active: Option<(Surface, TouchEvent)>,
}

impl<Surface: Clone, Slot: Copy + Eq> Contacts<Surface, Slot> {
    pub(crate) fn new() -> Self {
        Self {
            next: 0,
            slots: Vec::new(),
            active: None,
        }
    }

    pub(crate) fn down(
        &mut self,
        slot: Slot,
        surface: Surface,
        x: f64,
        y: f64,
    ) -> Option<(Surface, TouchEvent)> {
        if self.slots.contains(&slot) {
            return None;
        }
        self.slots.push(slot);
        // The pinned GPUI recognizer ignores additional fingers. Cancel the
        // first gesture and wait for all fingers to lift to avoid a false tap.
        if self.slots.len() != 1 {
            return self.finish(TouchPhase::Cancelled);
        }
        self.next += 1;
        let event = TouchEvent {
            id: TouchId(self.next),
            phase: TouchPhase::Started,
            position: point(px(x as f32), px(y as f32)),
            ..TouchEvent::default()
        };
        self.active = Some((surface.clone(), event.clone()));
        Some((surface, event))
    }

    pub(crate) fn motion(&mut self, slot: Slot, x: f64, y: f64) -> Option<(Surface, TouchEvent)> {
        if self.slots.as_slice() != [slot] {
            return None;
        }
        let (surface, event) = self.active.as_mut()?;
        event.phase = TouchPhase::Moved;
        event.position = point(px(x as f32), px(y as f32));
        Some((surface.clone(), event.clone()))
    }

    pub(crate) fn up(&mut self, slot: Slot) -> Option<(Surface, TouchEvent)> {
        let index = self.slots.iter().position(|id| *id == slot)?;
        self.slots.swap_remove(index);
        self.finish(TouchPhase::Ended)
    }

    pub(crate) fn cancel(&mut self) -> Option<(Surface, TouchEvent)> {
        self.cancel_where(|_| true)
    }

    /// Remove only the slots owned by a disappearing device or window.
    /// After a second finger, the remaining slots still suppress new taps.
    pub(crate) fn cancel_where(
        &mut self,
        remove: impl Fn(Slot) -> bool,
    ) -> Option<(Surface, TouchEvent)> {
        let previous = self.slots.len();
        self.slots.retain(|slot| !remove(*slot));
        if previous != self.slots.len() {
            self.finish(TouchPhase::Cancelled)
        } else {
            None
        }
    }

    fn finish(&mut self, phase: TouchPhase) -> Option<(Surface, TouchEvent)> {
        let (surface, mut event) = self.active.take()?;
        event.phase = phase;
        Some((surface, event))
    }
}
