use gpui::Window;

/// Ask the active macOS window to display an already pending GPUI update.
///
/// Call once after changing a scrolling backdrop and calling `cx.notify()`
/// in an input handler. Never call from render, layout or paint. This is a
/// best-effort hint, not an animation timer or a synchronous presentation.
/// Returns true if the layer request was made. Other platforms, hidden views
/// and non-key windows retain normal GPUI scheduling and return false.
/// With [`GlassBuffering::Double`], the helper also returns false to avoid
/// stale frames. With three buffers, a pending display-link repeat can
/// appear after a newer layer update. Prefer ordinary GPUI scheduling
/// when intermediate positions must stay in order.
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

/// Maximum number of drawables available to one GPUI Metal window.
/// GPUI uses three unless the app explicitly changes it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassBuffering {
    /// Shorter queue. A busy GPU can make the app wait for a free drawable.
    Double,
    /// Restore the pinned GPUI renderer’s default queue.
    Triple,
}

impl GlassBuffering {
    /// Call once after opening a window, outside render, layout and paint.
    /// This affects all content in that window. Display synchronization is unchanged.
    /// Returns false without changing the window on unsupported backends.
    #[must_use]
    pub fn apply(self, window: &Window) -> bool {
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        {
            use raw_window_handle::{HasWindowHandle, RawWindowHandle};
            unsafe extern "C" {
                fn gpg_set_glass_buffering(host: *mut std::ffi::c_void, limit: u32) -> bool;
            }
            let Ok(handle) = HasWindowHandle::window_handle(window) else {
                return false;
            };
            let RawWindowHandle::AppKit(view) = handle.as_raw() else {
                return false;
            };
            let limit = match self {
                Self::Double => 2,
                Self::Triple => 3,
            };
            // The handle borrows the view and the native helper retains no pointers.
            unsafe { gpg_set_glass_buffering(view.ns_view.as_ptr(), limit) }
        }
        #[cfg(any(not(target_os = "macos"), gpui_accesskit))]
        {
            let _ = window;
            false
        }
    }
}
