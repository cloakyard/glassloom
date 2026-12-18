//! Translate direct finger and pen-tip contacts. Consuming their WM_POINTER
//! sequence prevents DefWindowProc from also promoting it to mouse clicks.
use super::{
    touch::{Action, Phase},
    window::WindowsWindowInner,
};
use std::time::Duration;
use windows::Win32::{
    Foundation::{HWND, WPARAM},
    Graphics::Gdi::ScreenToClient,
    UI::{
        Input::{
            KeyboardAndMouse::GetCapture,
            Pointer::{
                GetPointerInfo, GetPointerPenInfo, POINTER_FLAG_CANCELED, POINTER_INFO,
                POINTER_PEN_INFO,
            },
        },
        WindowsAndMessaging::*,
    },
};

impl WindowsWindowInner {
    pub(super) fn handle_touch_message(&self, hwnd: HWND, msg: u32, wparam: WPARAM) -> bool {
        let id = (wparam.0 & 0xffff) as u32;
        let emit = |action| self.emit_touch(action, Duration::ZERO);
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
        let pen = info.pointerType == PT_PEN;
        // Synthetic pen devices can emit a plain UP even when the injector
        // requested cancellation. Keep both Win32 reports for the replay.
        #[cfg(debug_assertions)]
        if pen {
            static TRACE: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
            if *TRACE.get_or_init(|| std::env::var_os("GLASSLOOM_TRACE_PEN").is_some()) {
                println!("pen {phase:?} {} {}", info.pointerFlags.0, wparam.0 >> 16);
            }
        }
        // Either the snapshot or the message high word can report cancellation.
        let cancelled = info.pointerFlags.contains(POINTER_FLAG_CANCELED)
            || (wparam.0 >> 16) & POINTER_FLAG_CANCELED.0 as usize != 0;
        if pen {
            // Do not claim hover or a stroke started with another tool.
            if phase != Phase::Started && !self.touch.contains(id) {
                return false;
            }
            let mut detail = POINTER_PEN_INFO::default();
            if unsafe { GetPointerPenInfo(id, &mut detail) }.is_err() {
                if phase == Phase::Started {
                    self.touch.cancel(emit);
                    return false;
                }
                cancel();
                return true;
            }
            if detail.penFlags != PEN_FLAG_NONE {
                if phase == Phase::Started {
                    self.touch.cancel(emit);
                    return false;
                }
                // A barrel chord is an UPDATE, not a second DOWN. Roll
                // back once, even if the button is released before the tip.
                if phase == Phase::Moved && !cancelled {
                    self.touch.interrupt_pen(id, emit);
                } else {
                    cancel();
                }
                return true;
            }
        } else if info.pointerType != PT_TOUCH {
            if msg == WM_POINTERDOWN {
                self.touch.cancel(emit);
            }
            return false;
        }

        let mut client = info.ptPixelLocation;
        if cancelled || !unsafe { ScreenToClient(hwnd, &mut client) }.as_bool() {
            cancel();
            return true;
        }
        // Never turn a tap into a mouse up in the middle of a real mouse drag.
        if msg == WM_POINTERDOWN && !unsafe { GetCapture() }.is_invalid() {
            return true;
        }
        let scale = self.state.borrow().scale_factor;
        let at = [client.x as f32 / scale, client.y as f32 / scale];
        let sample_time = Duration::from_millis(info.dwTime.into());
        let send = |action| self.emit_touch(action, sample_time);
        if pen {
            self.touch.pen_input(id, phase, at, send);
        } else {
            self.touch.input(id, phase, at, send);
        }
        true
    }

    fn emit_touch(&self, action: Action, sample_time: Duration) -> bool {
        let Some(mut send) = self.state.borrow_mut().callbacks.input.take() else {
            return false;
        };
        let claimed = super::touch_events::dispatch(
            action,
            sample_time,
            super::current_modifiers(),
            &mut send,
        );
        self.state.borrow_mut().callbacks.input = Some(send);
        claimed
    }
}
