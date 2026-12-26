//! Directional edits share GPUI's competition with taps and scrolling.
//! The control owns the edit so a redraw can revoke it before a late up.
use gpui::{Along, App, Axis, Entity, Hitbox, Pixels, TouchDragEvent, TouchPhase, Window};
use std::time::Duration;

// Measured at the first decisive movement, not at the eventual lift.
pub(crate) const SCROLL_HOLD: Duration = Duration::from_millis(150);

/// A horizontal control in a scrolling parent can keep a vertical exit
/// without starting a horizontal edit. The down hit belongs to the original
/// preview, even if the lens grows or the selection changes before slop.
#[derive(Clone, Copy)]
pub(crate) enum ScrollGrip {
    Slider,
    Held(usize),
}

impl ScrollGrip {
    // Distinguish track hits before a pressed cap can grow over the finger.
    const TRACK: usize = usize::MAX;

    fn down_part(self, on_thumb: bool) -> usize {
        if !on_thumb {
            return Self::TRACK;
        }
        match self {
            Self::Slider => 0,
            Self::Held(part) => part,
        }
    }

    fn active(self, preview: Option<usize>, age: Duration) -> bool {
        match self {
            Self::Slider => {
                preview == Some(0) || (preview == Some(Self::TRACK) && age >= SCROLL_HOLD)
            }
            Self::Held(part) => preview == Some(part) && age >= SCROLL_HOLD,
        }
    }

    pub(crate) fn claim_vertical(
        self,
        event: &TouchDragEvent,
        owner: gpui::EntityId,
        w: &mut Window,
    ) -> bool {
        // Win32 delivers pen strokes through the same TouchDragEvent as
        // fingers. Preserve that platform's existing axis decision for both.
        !cfg!(target_os = "windows")
            && matches!(event.phase, TouchPhase::Started)
            && event.position != event.start_position
            && !w.default_prevented()
            && w.touch_preview_can_scroll(owner)
            && w.touch_preview_started_at(owner)
                .is_some_and(|at| self.active(w.touch_preview(owner), at.elapsed()))
            && w.claim_touch_drag_along(event, Axis::Vertical)
    }

    pub(crate) fn on_thumb(
        self,
        w: &mut Window,
        owner: gpui::EntityId,
        hit: Hitbox,
        thumb: gpui::Bounds<Pixels>,
        take: impl Fn(&mut Window, &mut App) + 'static,
    ) {
        on_press(w, owner, hit.clone(), move |at| {
            Some(self.down_part(thumb.contains(&at)))
        });
        w.on_mouse_event(move |event: &TouchDragEvent, phase, w, cx| {
            if phase.bubble()
                && matches!(event.phase, TouchPhase::Started)
                && hit.is_hovered_at(event.start_position, w)
                && self.claim_vertical(event, owner, w)
            {
                take(w, cx);
                cx.stop_propagation();
            }
        });
    }
}

/// Only the winning control may ask AppKit to present the first highlight.
/// Keep subsequent drag samples on the normal display link.
pub(crate) fn preview_press(w: &mut Window, owner: gpui::EntityId, part: usize, cx: &mut App) {
    w.preview_touch(owner, part, cx);
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    if w.touch_preview(owner) == Some(part) {
        crate::request_glass_frame(w);
    }
}

/// The stationary offer only paints feedback. A winning drag can read its
/// timestamp during the handoff. A pan clears it before scrolling.
pub(crate) fn on_press(
    w: &mut Window,
    owner: gpui::EntityId,
    hit: Hitbox,
    part: impl Fn(gpui::Point<Pixels>) -> Option<usize> + 'static,
) {
    on_stationary_contact(w, hit, move |at, w, cx| {
        if let Some(index) = part(at) {
            preview_press(w, owner, index, cx);
        }
    });
}

/// Offer the initial contact once, before movement establishes an axis.
pub(crate) fn on_stationary_contact(
    w: &mut Window,
    hit: Hitbox,
    offer: impl Fn(gpui::Point<Pixels>, &mut Window, &mut App) + 'static,
) {
    w.on_mouse_event(move |event: &TouchDragEvent, phase, w, cx| {
        let at = event.start_position;
        if phase.bubble()
            && matches!(event.phase, TouchPhase::Started)
            && event.position == at
            && hit.bounds.contains(&at)
            && at.x < hit.bounds.right()
            && at.y < hit.bounds.bottom()
            && hit.is_hovered_at(at, w)
        {
            offer(at, w, cx);
        }
    });
}

pub(crate) fn target(
    bounds: gpui::Bounds<Pixels>,
    area: Option<gpui::Size<Pixels>>,
    w: &mut Window,
) -> Hitbox {
    let hit = area.map_or(bounds, |size| {
        gpui::Bounds::new(
            bounds.center() - gpui::point(size.width / 2., size.height / 2.),
            size,
        )
    });
    w.insert_hitbox(hit, gpui::HitboxBehavior::Normal)
}

pub(crate) enum Capture {
    Available,
    Tracking,
    Blocked,
}

pub(crate) enum Drag {
    Start { origin: Pixels, at: Pixels },
    Move(Pixels),
    End(Pixels),
    Cancel,
}

pub(crate) fn on_drag<T: 'static, const N: usize>(
    w: &mut Window,
    axis: Axis,
    targets: [Hitbox; N],
    state: Entity<T>,
    capture: impl Fn(&T) -> Capture + 'static,
    handle: impl Fn(&Entity<T>, Drag, &mut Window, &mut App) + 'static,
) {
    w.on_mouse_event(move |event: &TouchDragEvent, phase, w, cx| {
        if !phase.bubble() {
            return;
        }
        let at = event.position.along(axis);
        let drag = match (capture(state.read(cx)), event.phase) {
            (Capture::Available, TouchPhase::Started) => {
                if !targets
                    .iter()
                    .any(|t| t.is_hovered_at(event.start_position, w))
                    || !w.claim_touch_drag_along(event, axis)
                {
                    return;
                }
                Drag::Start {
                    origin: event.start_position.along(axis),
                    at,
                }
            }
            (Capture::Tracking, TouchPhase::Moved) => Drag::Move(at),
            (Capture::Tracking, TouchPhase::Ended) => Drag::End(at),
            (Capture::Tracking, TouchPhase::Cancelled) => Drag::Cancel,
            _ => return,
        };
        handle(&state, drag, w, cx);
        cx.stop_propagation();
    });
}

/// Reserve layout space outside a control without expanding its mouse,
/// keyboard or accessibility geometry.
pub(crate) fn single_target(
    control: impl gpui::IntoElement,
    size: gpui::Size<Pixels>,
    action: Option<crate::button::PressAction>,
) -> impl gpui::IntoElement {
    tap_regions(control, size, Axis::Horizontal, 1, move |_, w, cx| {
        if let Some(press) = &action {
            press(w, cx);
        }
    })
}

/// Direct taps arrive as a synchronous press/release pair. Listen in front
/// of the visual control so it cannot also activate. A canceled gesture or
/// a swipe is never promoted to this pair. Each region owns both endpoints.
pub(crate) fn tap_regions(
    control: impl gpui::IntoElement,
    size: gpui::Size<Pixels>,
    axis: Axis,
    count: usize,
    activate: impl Fn(usize, &mut Window, &mut App) + 'static,
) -> impl gpui::IntoElement {
    use gpui::{HitboxBehavior, MouseDownEvent, MouseUpEvent, canvas, div, prelude::*};
    use std::{cell::Cell, rc::Rc};

    let taps = canvas(
        |bounds, w, _| w.insert_hitbox(bounds, HitboxBehavior::Normal),
        move |bounds, hit, w, _| {
            let region = move |at: gpui::Point<Pixels>, w: &Window| {
                // Half-open edges belong to only one neighboring target.
                if count == 0
                    || !bounds.contains(&at)
                    || at.x >= bounds.right()
                    || at.y >= bounds.bottom()
                    || !hit.is_hovered_at(at, w)
                {
                    return None;
                }
                let offset = (at - bounds.origin).along(axis);
                let length = bounds.size.along(axis);
                Some(
                    ((f32::from(offset) * count as f32 / f32::from(length)) as usize)
                        .min(count - 1),
                )
            };
            let armed = Rc::new(Cell::new(None));
            let down = armed.clone();
            let start = region.clone();
            w.on_mouse_event(move |event: &MouseDownEvent, phase, w, cx| {
                if phase.bubble()
                    && w.is_touch_tap()
                    && let Some(index) = start(event.position, w)
                {
                    down.set(Some(index));
                    w.prevent_default();
                    cx.stop_propagation();
                }
            });
            w.on_mouse_event(move |event: &MouseUpEvent, phase, w, cx| {
                if phase.bubble()
                    && w.is_touch_tap()
                    && let Some(index) = armed.take()
                {
                    if w.is_window_active() && region(event.position, w) == Some(index) {
                        activate(index, w, cx);
                    }
                    cx.stop_propagation();
                }
            });
        },
    )
    .absolute()
    .inset_0()
    .size_full();

    div()
        .relative()
        .flex_none()
        .flex()
        .items_center()
        .justify_center()
        .w(size.width)
        .h(size.height)
        .child(control)
        .child(taps)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn vertical_exit_uses_the_original_grip_and_the_age_at_first_movement() {
        // At 10 pt of travel the 80 and 100 ms XCTest holds measured about
        // 133 and 167 ms. Both ended far later. Only the former scrolled.
        let ms = Duration::from_millis;
        for grip in [ScrollGrip::Held(0), ScrollGrip::Held(1), ScrollGrip::Slider] {
            let part = grip.down_part(!matches!(grip, ScrollGrip::Slider));
            for t in [0, 80, 133, 149] {
                assert!(!grip.active(Some(part), ms(t)));
            }
            for t in [150, 167, 350, 720] {
                assert!(grip.active(Some(part), ms(t)));
            }
            assert!(!grip.active(None, ms(720)));
        }
        // A different selection or a switch track hit cannot inherit the hold.
        let selected = ScrollGrip::Held(1);
        assert!(!selected.active(Some(0), ms(720)));
        assert!(!selected.active(Some(selected.down_part(false)), ms(720)));
    }

    #[test]
    fn slider_thumb_alone_can_immediately_reserve_the_vertical_axis() {
        use gpui::{Bounds, point, px, size};
        let grip = ScrollGrip::Slider;
        let center = point(px(136.), px(13.));
        let rest = Bounds::centered_at(center, size(px(20.), px(16.)));
        let held = Bounds::centered_at(center, size(px(27.), px(22.)));
        let down = |p| Some(grip.down_part(rest.contains(&p)));
        assert!(grip.active(down(center), Duration::ZERO));
        for offset in [-12., 12.] {
            let rail = center + point(px(offset), px(0.));
            assert!(held.contains(&rail));
            assert!(!grip.active(down(rail), Duration::from_millis(133)));
            assert!(grip.active(down(rail), Duration::from_millis(167)));
        }
    }
}
