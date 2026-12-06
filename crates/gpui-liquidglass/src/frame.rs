use gpui::Window;

/// Ask the active macOS window to display an already pending GPUI update.
///
/// Call once after changing a scrolling backdrop and calling `cx.notify()`
/// in an input handler. Never call from render, layout or paint. This is a
/// best-effort hint, not an animation timer or a synchronous presentation.
/// Returns true if the layer request was made. Other platforms, hidden views
/// and non-key windows retain normal GPUI scheduling and return false.
pub fn request_glass_frame(window: &Window) -> bool {
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    {
        use raw_window_handle::{HasWindowHandle, RawWindowHandle};
        unsafe extern "C" {
            fn gpg_request_glass_frame(host: *mut std::ffi::c_void) -> bool;
        }
        let Ok(handle) = HasWindowHandle::window_handle(window) else {
            return false;
        };
        let RawWindowHandle::AppKit(view) = handle.as_raw() else {
            return false;
        };
        // The borrowed handle keeps the NSView valid for this call. The
        // helper checks the UI thread and retains no pointer to the view.
        unsafe { gpg_request_glass_frame(view.ns_view.as_ptr()) }
    }
    #[cfg(any(not(target_os = "macos"), gpui_accesskit))]
    {
        let _ = window;
        false
    }
}
