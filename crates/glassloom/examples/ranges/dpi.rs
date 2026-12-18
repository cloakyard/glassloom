//! Exercise GPUI's real DPI change handler on a fixed 96 DPI Windows runner.
//! This affects only the example in --study mode, never the system setting.
use windows::Win32::{
    Foundation::{HWND, LPARAM, RECT, WPARAM},
    UI::{
        Input::KeyboardAndMouse::GetActiveWindow,
        WindowsAndMessaging::{GetClientRect, GetWindowRect, SendMessageW, WM_DPICHANGED},
    },
};

pub fn simulate(key: &str) {
    let dpi = match key {
        "1" => 96,
        "2" => 120,
        "3" => 144,
        "4" => 192,
        _ => return,
    };
    let mut outer = RECT::default();
    let mut client = RECT::default();
    // GetActiveWindow returns the current UI thread's own window.
    let handle = unsafe {
        let hwnd = GetActiveWindow();
        GetClientRect(hwnd, &mut client).unwrap();
        GetWindowRect(hwnd, &mut outer).unwrap();
        hwnd.0 as usize
    };
    let dx = super::WIDTH * dpi / 96 - client.right;
    let dy = super::HEIGHT * dpi / 96 - client.bottom;
    let suggested = RECT {
        left: outer.left - dx / 2,
        top: outer.top - dy / 2,
        right: outer.right + dx - dx / 2,
        bottom: outer.bottom + dy - dy / 2,
    };
    // Send synchronously from outside the input callback to avoid a reentrant
    // GPUI resize. The suggested rectangle stays live until the handler returns.
    std::thread::spawn(move || unsafe {
        let _ = SendMessageW(
            HWND(handle as _),
            WM_DPICHANGED,
            Some(WPARAM(dpi as usize * 0x10001)),
            Some(LPARAM((&raw const suggested) as isize)),
        );
    });
}
