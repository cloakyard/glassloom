//! Deliver gestures through the same GPUI listeners on both desktop backends.
use super::touch::{Action, Phase, Position};
use crate::{
    DispatchEventResult, Modifiers, MouseButton, MouseDownEvent, MouseUpEvent, Pixels,
    PlatformInput, Point, ScrollDelta, ScrollWheelEvent, TouchDragEvent, TouchPhase, point, px,
};

pub(super) fn dispatch(
    action: Action,
    sample_time: std::time::Duration,
    modifiers: Modifiers,
    send: &mut dyn FnMut(PlatformInput) -> DispatchEventResult,
) -> bool {
    let result = match action {
        Action::Begin(at, press) => send(PlatformInput::TouchDrag(TouchDragEvent {
            sample_time,
            pending_press: press.0,
            phase: TouchPhase::Started,
            start_position: position(at),
            position: position(at),
        })),
        Action::CancelPress => send(PlatformInput::TouchPressCancelled),
        Action::Tap(origin, at) => {
            send(PlatformInput::TouchMouseDown(MouseDownEvent {
                button: MouseButton::Left,
                position: position(origin),
                modifiers,
                click_count: 1,
                first_mouse: false,
            }));
            send(PlatformInput::TouchMouseUp(MouseUpEvent {
                button: MouseButton::Left,
                position: position(at),
                modifiers,
                click_count: 1,
            }))
        }
        Action::Hold(phase, origin, at) => send(PlatformInput::LongPress(crate::LongPressEvent {
            phase: phase.into(),
            start_position: position(origin),
            position: position(at),
        })),
        Action::Drag(phase, origin, at) => send(PlatformInput::TouchDrag(TouchDragEvent {
            sample_time,
            pending_press: Default::default(),
            phase: phase.into(),
            start_position: position(origin),
            position: position(at),
        })),
        Action::Scroll(phase, origin, delta) => send(PlatformInput::TouchScroll(
            ScrollWheelEvent {
                position: position(origin),
                delta: ScrollDelta::Pixels(position(delta)),
                modifiers,
                touch_phase: phase.into(),
            },
            sample_time,
        )),
    };
    result.default_prevented
}

fn position([x, y]: Position) -> Point<Pixels> {
    point(px(x), px(y))
}

impl From<Phase> for TouchPhase {
    fn from(phase: Phase) -> Self {
        match phase {
            Phase::Started => Self::Started,
            Phase::Moved => Self::Moved,
            Phase::Ended => Self::Ended,
            Phase::Cancelled => Self::Cancelled,
        }
    }
}
