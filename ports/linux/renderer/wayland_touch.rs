use gpui::{TouchEvent, TouchId, TouchPhase, point, px};

/// Wayland can reuse a slot immediately after up. GPUI needs a fresh id for
/// every gesture and all phases must go to the original surface.
pub(crate) struct Contacts<Surface> {
    next: u64,
    slots: Vec<i32>,
    active: Option<(Surface, TouchEvent)>,
}

impl<Surface: Clone> Contacts<Surface> {
    pub(crate) fn new() -> Self {
        Self {
            next: 0,
            slots: Vec::new(),
            active: None,
        }
    }

    pub(crate) fn down(
        &mut self,
        slot: i32,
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

    pub(crate) fn motion(&mut self, slot: i32, x: f64, y: f64) -> Option<(Surface, TouchEvent)> {
        if self.slots.as_slice() != [slot] {
            return None;
        }
        let (surface, event) = self.active.as_mut()?;
        event.phase = TouchPhase::Moved;
        event.position = point(px(x as f32), px(y as f32));
        Some((surface.clone(), event.clone()))
    }

    pub(crate) fn up(&mut self, slot: i32) -> Option<(Surface, TouchEvent)> {
        let index = self.slots.iter().position(|id| *id == slot)?;
        self.slots.swap_remove(index);
        self.finish(TouchPhase::Ended)
    }

    pub(crate) fn cancel(&mut self) -> Option<(Surface, TouchEvent)> {
        self.slots.clear();
        self.finish(TouchPhase::Cancelled)
    }

    fn finish(&mut self, phase: TouchPhase) -> Option<(Surface, TouchEvent)> {
        let (surface, mut event) = self.active.take()?;
        event.phase = phase;
        Some((surface, event))
    }
}
