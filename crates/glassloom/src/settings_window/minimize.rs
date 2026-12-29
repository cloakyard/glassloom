//! Keep window lifetime separate from native minimization. Desktop callbacks
//! run inside the OS event loop and must never re-enter a borrowed GPUI app.
use async_channel::Sender;
use gpui::Window;

#[cfg(all(gpui_accesskit, target_os = "linux"))]
pub(super) fn observe(window: &Window, sender: Sender<bool>) {
    window.on_minimized_change(move |hidden| {
        let _ = sender.try_send(hidden);
    });
}

#[cfg(target_os = "macos")]
pub(super) fn observe(window: &Window, sender: Sender<bool>) {
    use raw_window_handle::{HasWindowHandle, RawWindowHandle};
    use std::ffi::c_void;
    unsafe extern "C" {
        fn gpg_observe_minimize(
            host: *mut c_void,
            context: *mut c_void,
            changed: extern "C" fn(*mut c_void, bool),
            cleanup: extern "C" fn(*mut c_void),
        );
    }
    extern "C" fn changed(context: *mut c_void, hidden: bool) {
        // The view's observer owns the sender until it unregisters.
        let _ = unsafe { &*context.cast::<Sender<bool>>() }.try_send(hidden);
    }
    extern "C" fn cleanup(context: *mut c_void) {
        drop(unsafe { Box::from_raw(context.cast::<Sender<bool>>()) });
    }
    if let Ok(handle) = HasWindowHandle::window_handle(window)
        && let RawWindowHandle::AppKit(view) = handle.as_raw()
    {
        unsafe {
            gpg_observe_minimize(
                view.ns_view.as_ptr(),
                Box::into_raw(Box::new(sender)).cast(),
                changed,
                cleanup,
            );
        }
    }
}

#[cfg(target_os = "windows")]
pub(super) fn observe(window: &Window, sender: Sender<bool>) {
    use raw_window_handle::{HasWindowHandle, RawWindowHandle};
    use windows::Win32::{
        Foundation::{HWND, LPARAM, LRESULT, WPARAM},
        UI::{
            Shell::{DefSubclassProc, RemoveWindowSubclass, SetWindowSubclass},
            WindowsAndMessaging::{SIZE_MINIMIZED, WM_NCDESTROY, WM_SIZE},
        },
    };

    struct Observer {
        sender: Sender<bool>,
        minimized: bool,
    }
    unsafe extern "system" fn callback(
        hwnd: HWND,
        msg: u32,
        wparam: WPARAM,
        lparam: LPARAM,
        id: usize,
        data: usize,
    ) -> LRESULT {
        let ptr = data as *mut Observer;
        if msg == WM_NCDESTROY {
            unsafe {
                let _ = RemoveWindowSubclass(hwnd, Some(callback), id);
                drop(Box::from_raw(ptr));
            }
        } else if msg == WM_SIZE {
            let minimized = wparam.0 == SIZE_MINIMIZED as usize;
            // Only transitions need a task wakeup, never ordinary resizes.
            let state = unsafe { &mut *ptr };
            if state.minimized != minimized {
                state.minimized = minimized;
                let _ = state.sender.try_send(minimized);
            }
        }
        unsafe { DefSubclassProc(hwnd, msg, wparam, lparam) }
    }
    if let Ok(handle) = HasWindowHandle::window_handle(window)
        && let RawWindowHandle::Win32(host) = handle.as_raw()
    {
        let hwnd = HWND(host.hwnd.get() as *mut _);
        let ptr = Box::into_raw(Box::new(Observer {
            sender,
            minimized: false,
        }));
        // Win32 removes the subclass when its window dies. Transfer ownership
        // only on successful installation and never retain a window reference.
        if !unsafe { SetWindowSubclass(hwnd, Some(callback), ptr as usize, ptr as usize) }.as_bool()
        {
            drop(unsafe { Box::from_raw(ptr) });
        }
    }
}

#[cfg(not(any(
    target_os = "windows",
    target_os = "macos",
    all(target_os = "linux", gpui_accesskit)
)))]
pub(super) fn observe(_: &Window, _: Sender<bool>) {}
