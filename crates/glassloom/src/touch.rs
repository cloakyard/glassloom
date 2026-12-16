//! Directional edits share GPUI's competition with taps and scrolling.
//! The control owns the edit so a redraw can revoke it before a late up.
use gpui::{Along, App, Axis, Entity, Hitbox, Pixels, TouchDragEvent, TouchPhase, Window};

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

/// A resolved tap arrives as a synchronous press/release pair. Listen in
/// front of the visual button so it cannot also activate. Drags and scrolls
/// never produce this pair, so a parent can still own either gesture.
pub(crate) fn tap_target(action: Option<crate::button::PressAction>) -> impl gpui::IntoElement {
    use gpui::{HitboxBehavior, MouseDownEvent, MouseUpEvent, Styled, canvas};
    use std::{cell::Cell, rc::Rc};

    canvas(
        |bounds, w, _| w.insert_hitbox(bounds, HitboxBehavior::Normal),
        move |bounds, hit, w, _| {
            // Half-open edges assign a shared boundary to just one neighbor.
            let inside = move |at: gpui::Point<Pixels>, w: &Window| {
                bounds.contains(&at)
                    && at.x < bounds.right()
                    && at.y < bounds.bottom()
                    && hit.is_hovered_at(at, w)
            };
            let armed = Rc::new(Cell::new(false));
            let down = armed.clone();
            let start = inside.clone();
            w.on_mouse_event(move |event: &MouseDownEvent, phase, w, cx| {
                if phase.bubble() && w.is_touch_tap() && start(event.position, w) {
                    down.set(true);
                    w.prevent_default();
                    cx.stop_propagation();
                }
            });
            w.on_mouse_event(move |event: &MouseUpEvent, phase, w, cx| {
                if !phase.bubble() || !w.is_touch_tap() || !armed.replace(false) {
                    return;
                }
                if inside(event.position, w)
                    && w.is_window_active()
                    && let Some(press) = &action
                {
                    press(w, cx);
                }
                cx.stop_propagation();
            });
        },
    )
    .absolute()
    .inset_0()
    .size_full()
}
