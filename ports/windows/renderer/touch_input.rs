//! Translate only direct touchscreen contacts. Consuming their WM_POINTER
//! sequence prevents DefWindowProc from also promoting it to mouse clicks.
use super::{
    current_modifiers,
    touch::{Action, Phase, Position},
    window::WindowsWindowInner,
};
use crate::{
    MouseButton, MouseDownEvent, MouseUpEvent, Pixels, PlatformInput, Point, ScrollDelta,
    ScrollWheelEvent, TouchDragEvent, TouchPhase, point, px,
};
use windows::Win32::{
    Foundation::{HWND, WPARAM},
    Graphics::Gdi::ScreenToClient,
    UI::{
        Input::{
            KeyboardAndMouse::GetCapture,
            Pointer::{GetPointerInfo, POINTER_FLAG_CANCELED, POINTER_INFO},
        },
        WindowsAndMessaging::*,
    },
};

impl WindowsWindowInner {
    pub(super) fn handle_touch_message(&self, hwnd: HWND, msg: u32, wparam: WPARAM) -> bool {
        let id = (wparam.0 & 0xffff) as u32;
        let emit = |action| self.emit_touch(action);
        let cancel = || self.touch.input(id, Phase::Cancelled, [0.; 2], emit);
        let phase = match msg {
            WM_POINTERDOWN => Phase::Started,
            WM_POINTERUPDATE => Phase::Moved,
            WM_POINTERUP => Phase::Ended,
            WM_POINTERCAPTURECHANGED if self.touch.contains(id) => {
                cancel();
                return true;
            }
            WM_ACTIVATE if wparam.0 & 0xffff != 0 => return false,
            WM_CANCELMODE | WM_KILLFOCUS | WM_ACTIVATE | WM_DPICHANGED | WM_SIZE | WM_DESTROY
            | WM_LBUTTONDOWN | WM_RBUTTONDOWN | WM_MBUTTONDOWN | WM_XBUTTONDOWN => {
                self.touch.cancel(emit);
                return false;
            }
            _ => return false,
        };

        let mut info = POINTER_INFO::default();
        // Read the full screen coordinates before any callback can pump messages.
        if unsafe { GetPointerInfo(id, &mut info) }.is_err() {
            if self.touch.contains(id) {
                cancel();
                return true;
            }
            return false;
        }
        if info.pointerType != PT_TOUCH {
            if msg == WM_POINTERDOWN {
                self.touch.cancel(emit);
            }
            return false;
        }

        let mut client = info.ptPixelLocation;
        if info.pointerFlags.contains(POINTER_FLAG_CANCELED)
            || !unsafe { ScreenToClient(hwnd, &mut client) }.as_bool()
        {
            cancel();
            return true;
        }
        // Never turn a tap into a mouse up in the middle of a real mouse drag.
        if msg == WM_POINTERDOWN && !unsafe { GetCapture() }.is_invalid() {
            return true;
        }
        let scale = self.state.borrow().scale_factor;
        let at = [client.x as f32 / scale, client.y as f32 / scale];
        self.touch.input(id, phase, at, emit);
        true
    }

    fn emit_touch(&self, action: Action) -> bool {
        let Some(mut send) = self.state.borrow_mut().callbacks.input.take() else {
            return false;
        };
        let modifiers = current_modifiers();
        let result = match action {
            Action::Tap(origin, at) => {
                send(PlatformInput::MouseDown(MouseDownEvent {
                    button: MouseButton::Left,
                    position: position(origin),
                    modifiers,
                    click_count: 1,
                    first_mouse: false,
                }));
                send(PlatformInput::MouseUp(MouseUpEvent {
                    button: MouseButton::Left,
                    position: position(at),
                    modifiers,
                    click_count: 1,
                }))
            }
            Action::Drag(phase, origin, at) => send(PlatformInput::TouchDrag(TouchDragEvent {
                phase: phase.into(),
                start_position: position(origin),
                position: position(at),
            })),
            Action::Scroll(phase, origin, delta) => {
                send(PlatformInput::ScrollWheel(ScrollWheelEvent {
                    position: position(origin),
                    delta: ScrollDelta::Pixels(position(delta)),
                    modifiers,
                    touch_phase: phase.into(),
                }))
            }
        };
        self.state.borrow_mut().callbacks.input = Some(send);
        result.default_prevented
    }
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
