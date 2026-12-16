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
