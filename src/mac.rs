use std::{
    ffi::{CString, c_char, c_void},
    path::Path,
};

use futures_channel::oneshot;
use gpui::{Bounds, Pixels, Window};
use raw_window_handle::{HasWindowHandle, RawWindowHandle};

unsafe extern "C" {
    fn probe_has_appkit_glass() -> bool;
    fn probe_native_glass(
        view: *mut c_void,
        kind: i32,
        regular: bool,
        x: f64,
        y: f64,
        w: f64,
        h: f64,
    );
    fn probe_capture(
        view: *mut c_void,
        path: *const c_char,
        context: *mut c_void,
        finished: extern "C" fn(*mut c_void, bool),
    );
}

fn host(window: &Window) -> *mut c_void {
    let RawWindowHandle::AppKit(handle) = HasWindowHandle::window_handle(window).unwrap().as_raw()
    else {
        unreachable!("macOS GPUI window must be backed by an NSView");
    };
    handle.ns_view.as_ptr()
}

pub fn has_native() -> bool {
    unsafe { probe_has_appkit_glass() }
}

pub fn place_native(window: &Window, bounds: Bounds<Pixels>, mode: super::Mode, regular: bool) {
    let scalar = |value: Pixels| f64::from(f32::from(value));
    // GPUI owns the view for the duration of this main-thread paint call.
    unsafe {
        probe_native_glass(
            host(window),
            match mode {
                super::Mode::Native => 1,
                super::Mode::SwiftUI => 2,
                _ => 0,
            },
            regular,
            scalar(bounds.origin.x),
            scalar(bounds.origin.y),
            scalar(bounds.size.width),
            scalar(bounds.size.height),
        )
    }
}

pub fn capture(window: &Window, path: &Path) -> oneshot::Receiver<bool> {
    extern "C" fn finished(context: *mut c_void, ok: bool) {
        // Each native completion consumes precisely one sender.
        let sender = unsafe { Box::from_raw(context.cast::<oneshot::Sender<bool>>()) };
        let _ = sender.send(ok);
    }
    let path = CString::new(path.as_os_str().as_encoded_bytes()).unwrap();
    let (sender, receiver) = oneshot::channel();
    // The native function copies the filename and window ID before returning.
    unsafe {
        probe_capture(
            host(window),
            path.as_ptr(),
            Box::into_raw(Box::new(sender)).cast(),
            finished,
        )
    }
    receiver
}
