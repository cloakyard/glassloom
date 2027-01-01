//! Keep direct pans on the scroll views present at contact down. Rendered
//! hitbox numbers only live for a frame, while a reader survives redraws.
use super::{Frame, HitboxBehavior, Pixels, Point, Window};
use std::{cell::RefCell, rc::Weak, time::Instant};

pub(super) type Target = Weak<RefCell<Point<Pixels>>>;

#[derive(Default)]
pub(super) struct Route {
    // Front to back, including scrollable ancestors. A weak reference keeps
    // the allocation's identity distinct without retaining the old content.
    targets: Vec<Target>,
    cancelled: bool,
    // A key may arrive before the release or even before the next paint.
    pub(super) interrupted_tap: bool,
    // Keep the down time alongside the hit. A removed control is never
    // retained, and its replacement cannot inherit a held appearance.
    feedback: Option<(crate::EntityId, usize, Instant)>,
}

impl Frame {
    fn scroll_targets(&self, at: Point<Pixels>) -> impl Iterator<Item = &Target> {
        let mut blocked = false;
        self.hitboxes
            .iter()
            .rev()
            .take_while(move |hit| {
                if blocked {
                    return false;
                }
                blocked = hit.behavior == HitboxBehavior::BlockMouse
                    && hit.bounds.intersect(&hit.content_mask.bounds).contains(&at);
                true
            })
            .filter_map(move |hit| {
                let target = hit.scroll_target.as_ref()?;
                hit.bounds
                    .intersect(&hit.content_mask.bounds)
                    .contains(&at)
                    .then_some(target)
            })
    }
}

impl Window {
    /// Offer visual feedback while a direct touch is still undecided.
    /// The frontmost interested control wins without claiming the gesture.
    pub fn preview_touch(&mut self, owner: crate::EntityId, part: usize, cx: &mut crate::App) {
        if self.touch_route.feedback.is_none() && self.is_window_active() {
            self.touch_route.feedback = Some((owner, part, Instant::now()));
            cx.notify(owner);
        }
    }

    /// Read the subtarget held by a pending contact on this control.
    pub fn touch_preview(&self, owner: crate::EntityId) -> Option<usize> {
        self.pending_preview(owner).map(|(part, _)| part)
    }

    /// Start the lift on the input clock even if the first paint is late.
    pub fn touch_preview_started_at(&self, owner: crate::EntityId) -> Option<Instant> {
        self.pending_preview(owner).map(|(_, at)| at)
    }

    /// Did this contact begin on a scroll route? Use the original hit
    /// list so a repaint cannot change a pending control's repeat clock.
    pub fn touch_preview_can_scroll(&self, owner: crate::EntityId) -> bool {
        self.pending_preview(owner).is_some() && !self.touch_route.targets.is_empty()
    }

    fn pending_preview(&self, owner: crate::EntityId) -> Option<(usize, Instant)> {
        let (id, part, at) = self.touch_route.feedback?;
        (id == owner && self.is_window_active()).then_some((part, at))
    }

    pub(super) fn interrupt_touch_preview(&mut self, cx: &mut crate::App) {
        if self.touch_route.feedback.is_some() {
            self.touch_route.interrupted_tap = true;
            self.end_touch_preview(cx);
        }
    }

    pub(super) fn end_touch_preview(&mut self, cx: &mut crate::App) {
        if let Some((owner, _, _)) = self.touch_route.feedback.take() {
            cx.notify(owner);
        }
    }

    pub(super) fn begin_scroll_route(&mut self, at: Point<Pixels>) {
        let route = &mut self.touch_route;
        route.cancelled = false;
        route.interrupted_tap = false;
        route.targets.clear();
        route
            .targets
            .extend(self.rendered_frame.scroll_targets(at).cloned());
    }

    pub(super) fn accepts_scroll_route(&mut self, at: Point<Pixels>) -> bool {
        let route = &mut self.touch_route;
        if route.cancelled {
            return false;
        }
        let frame = &self.rendered_frame;
        let mut current = frame.scroll_targets(at).peekable();
        // Once an ancestor takes over, a child can move away from the
        // original hit point. Allow it to leave the path only while it is
        // still mounted. Dismissing it must not scroll the page underneath.
        for previous in &route.targets {
            if current
                .next_if(|candidate| previous.ptr_eq(candidate))
                .is_some()
            {
                continue;
            }
            if current.peek().is_none()
                || !frame.hitboxes.iter().any(|hit| {
                    hit.scroll_target
                        .as_ref()
                        .is_some_and(|key| previous.ptr_eq(key))
                })
            {
                route.cancelled = true;
                return false;
            }
        }
        // A new sibling, sheet or replacement must wait for its own contact.
        route.cancelled = current.next().is_some();
        !route.cancelled
    }
}
