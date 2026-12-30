use std::{
    ffi::{CString, c_char, c_void},
    path::Path,
};

use futures_channel::oneshot;
use gpui::{Bounds, Pixels, Window};
use raw_window_handle::{HasWindowHandle, RawWindowHandle};

unsafe extern "C" {
    fn probe_replace_surface(view: *mut c_void) -> bool;
    fn probe_reduce_motion() -> bool;
    fn probe_reduce_transparency() -> bool;
    fn probe_run_focus_peer();
    fn probe_start_focus_peer() -> bool;
    fn probe_set_application_focus(foreground: bool);
    fn probe_check_contrast(increased: bool) -> bool;
    fn probe_set_capture_appearance(view: *mut c_void, dark: bool);
    fn probe_set_capture_key(view: *mut c_void, key: bool);
    fn probe_has_appkit_glass() -> bool;
    fn probe_collection_wheel(view: *mut c_void, x: f64, y: f64, dx: i32, dy: i32) -> bool;
    fn probe_strength_pointer(view: *mut c_void, phase: u8, x: f64, y: f64, clicks: u8);
    fn probe_native_glass(
        view: *mut c_void,
        kind: i32,
        strength: u8,
        x: f64,
        y: f64,
        w: f64,
        h: f64,
    );
    fn probe_capture(
        view: *mut c_void,
        path: *const c_char,
        dark: bool,
        context: *mut c_void,
        finished: extern "C" fn(*mut c_void, bool),
    );
}

pub fn replace_surface(window: &Window) {
    assert!(
        unsafe { probe_replace_surface(host(window)) },
        "backing layer replacement failed"
    );
}

pub fn slider_preferences() -> (bool, bool) {
    unsafe { (probe_reduce_motion(), probe_reduce_transparency()) }
}

pub fn run_focus_peer() {
    unsafe { probe_run_focus_peer() }
}

pub fn start_focus_peer() {
    assert!(
        unsafe { probe_start_focus_peer() },
        "could not start the focus companion"
    );
}

pub fn set_application_focus(foreground: bool) {
    unsafe { probe_set_application_focus(foreground) }
}

pub fn check_contrast(increased: bool) -> bool {
    unsafe { probe_check_contrast(increased) }
}

pub(crate) fn host(window: &Window) -> *mut c_void {
    let RawWindowHandle::AppKit(handle) = HasWindowHandle::window_handle(window).unwrap().as_raw()
    else {
        unreachable!("macOS GPUI window must be backed by an NSView");
    };
    handle.ns_view.as_ptr()
}

pub fn set_capture_appearance(window: &Window, dark: bool) {
    unsafe { probe_set_capture_appearance(host(window), dark) }
}

pub fn set_capture_key(window: &Window, key: bool) {
    unsafe { probe_set_capture_key(host(window), key) }
}

pub fn has_native() -> bool {
    unsafe { probe_has_appkit_glass() }
}

pub fn place_native(window: &Window, bounds: Bounds<Pixels>, mode: super::Mode, strength: u8) {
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
            strength,
            scalar(bounds.origin.x),
            scalar(bounds.origin.y),
            scalar(bounds.size.width),
            scalar(bounds.size.height),
        )
    }
}

pub fn collection_wheel(window: &Window, x: f64, y: f64, dx: i32, dy: i32) {
    assert!(try_collection_wheel(window, x, y, dx, dy));
}

pub fn try_collection_wheel(window: &Window, x: f64, y: f64, dx: i32, dy: i32) -> bool {
    unsafe { probe_collection_wheel(host(window), x, y, dx, dy) }
}

pub fn strength_pointer(window: &Window, phase: u8, point: gpui::Point<Pixels>) {
    pointer_clicks(window, phase, point, 1);
}

pub fn pointer_clicks(window: &Window, phase: u8, point: gpui::Point<Pixels>, clicks: u8) {
    unsafe {
        probe_strength_pointer(
            host(window),
            phase,
            f32::from(point.x).into(),
            f32::from(point.y).into(),
            clicks,
        )
    }
}

/// GPUI runs frame callbacks before presentation. Wait across a complete
/// frame after the settling timer so an updated AX tree or menu selection
/// isn't sampled alongside the preceding drawable. Do not force a repaint.
pub fn capture_barrier(window: &Window) -> oneshot::Receiver<()> {
    let (presented, ready) = oneshot::channel();
    window.on_next_frame(move |w, _| {
        w.on_next_frame(move |_, _| {
            let _ = presented.send(());
        });
    });
    ready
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
            matches!(
                window.appearance(),
                gpui::WindowAppearance::Dark | gpui::WindowAppearance::VibrantDark
            ),
            Box::into_raw(Box::new(sender)).cast(),
            finished,
        )
    }
    receiver
}

pub fn notebook_menu(path: &Path, title: &str) {
    unsafe extern "C" {
        fn probe_notebook_menu(file: *const c_char, command: *const c_char);
    }
    let file = CString::new(path.as_os_str().as_encoded_bytes()).unwrap();
    let command = CString::new(title).unwrap();
    unsafe { probe_notebook_menu(file.as_ptr(), command.as_ptr()) }
}
