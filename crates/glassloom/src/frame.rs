use gpui::Window;

/// Install the system window background behind a transparent GPUI root.
///
/// Call once in the window factory after choosing the appearance. If this
/// returns false, paint a fallback in the root view. Only AppKit windows
/// with a transparent rendering layer can use the native background.
#[must_use]
pub fn use_system_window_background(window: &Window) -> bool {
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    {
        use raw_window_handle::{HasWindowHandle, RawWindowHandle};
        unsafe extern "C" {
            fn gpg_system_window_background(host: *mut std::ffi::c_void) -> bool;
        }
        let Ok(handle) = HasWindowHandle::window_handle(window) else {
            return false;
        };
        let RawWindowHandle::AppKit(view) = handle.as_raw() else {
            return false;
        };
        // The view is borrowed for the duration of this main-thread call.
        unsafe { gpg_system_window_background(view.ns_view.as_ptr()) }
    }
    #[cfg(any(not(target_os = "macos"), gpui_accesskit))]
    {
        let _ = window;
        false
    }
}

/// Resolve the opaque AppKit window color for painting behind a glass surface.
/// The native window background is outside the Metal drawable. Call during
/// render after [installing the system color](use_system_window_background)
/// so the glass samples the current appearance. Returns `None` on other hosts
/// and when the window deliberately lets the desktop show through.
pub fn window_backdrop(window: &Window) -> Option<gpui::Hsla> {
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    {
        use raw_window_handle::{HasWindowHandle, RawWindowHandle};
        unsafe extern "C" {
            fn gpg_window_backdrop(host: *mut std::ffi::c_void, rgba: *mut u32) -> bool;
        }
        let handle = HasWindowHandle::window_handle(window).ok()?;
        let RawWindowHandle::AppKit(view) = handle.as_raw() else {
            return None;
        };
        let mut color = 0;
        // Both pointers are borrowed only for this synchronous main-thread read.
        unsafe { gpg_window_backdrop(view.ns_view.as_ptr(), &mut color) }
            .then(|| gpui::rgba(color).into())
    }
    #[cfg(any(not(target_os = "macos"), gpui_accesskit))]
    {
        let _ = window;
        None
    }
}

/// Ask the active macOS window to display an already pending GPUI update.
///
/// Call once after changing a scrolling backdrop and calling `cx.notify()`
/// in an input handler. Never call from render, layout or paint. This is a
/// best-effort hint, not an animation timer or a synchronous presentation.
/// Returns true when the window accepted or coalesced the hint. On an
/// active, visible Metal window with two or three drawables it wakes the normal display
/// queue. Once Metal confirms the input scene was displayed, GPUI can
/// skip redundant presentations until the scene changes. A missing or
/// skipped presentation still allows retries after the short input guard.
/// This does not guarantee a presentation or a particular latency.
/// An active frame callback, live resize, other platforms and
/// [confirmed redraws](GlassFramePacing::Confirmed) return false.
pub fn request_glass_frame(window: &Window) -> bool {
    request_frame(window, false)
}

pub(crate) fn request_tracking_frame(window: &Window) {
    request_frame(window, true);
}

fn request_frame(window: &Window, tracking: bool) -> bool {
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    {
        use raw_window_handle::{HasWindowHandle, RawWindowHandle};
        unsafe extern "C" {
            fn gpg_can_request_glass_frame(
                host: *mut std::ffi::c_void,
                two_drawables: *mut bool,
            ) -> bool;
        }
        if window.confirmed_redraws() {
            return false;
        }
        let Ok(handle) = HasWindowHandle::window_handle(window) else {
            return false;
        };
        let RawWindowHandle::AppKit(view) = handle.as_raw() else {
            return false;
        };
        // The borrowed handle keeps the NSView valid for this call. The
        // helper checks the UI thread and retains no pointer to the view.
        let mut two_drawables = false;
        let requested =
            unsafe { gpg_can_request_glass_frame(view.ns_view.as_ptr(), &mut two_drawables) };
        if !requested {
            return false;
        }
        if tracking && two_drawables {
            // Smooth slider tracking reserves a slot for the interpolated
            // frame. Never queue a second, ordered wake for the same motion.
            window.request_tracking_frame();
            return false;
        }
        window.request_ordered_frame()
    }
    #[cfg(any(not(target_os = "macos"), gpui_accesskit))]
    {
        let _ = (window, tracking);
        false
    }
}

/// Maximum number of drawables available to one GPUI Metal window.
/// GPUI uses three unless the app explicitly changes it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassBuffering {
    /// Shorter queue. Accepts [request_glass_frame] on the usual input path.
    /// A busy GPU can make the app wait for a free drawable. Measure input
    /// latency and spacing at the intended window size before opting in.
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

/// Per-window control over speculative Metal redraws after input.
/// This does not change the drawable count or disable display synchronization.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum GlassFramePacing {
    /// Keep GPUI's refresh boost during active input. At startup or after
    /// 50 ms without input, stop continuous repeats once Metal shows one.
    /// Allow one late refresh within GPUI's existing one-second window
    /// to keep the display ready for the next input. An ordered input hint
    /// can confirm the scene sooner. Missing confirmations allow retries.
    #[default]
    Standard,
    /// Stop repeating an unchanged scene once Metal reports that it was shown.
    /// New scenes and explicit display requests always draw. Without a positive
    /// presentation timestamp GPUI keeps its ordinary one-second fallback.
    /// This disables the optional [request_glass_frame] input hint.
    Confirmed,
}

impl GlassFramePacing {
    /// Apply outside render, layout and paint, for example after opening the
    /// window. Returns false on unsupported backends. Use [Self::Standard]
    /// to restore the default scheduling.
    #[must_use]
    pub fn apply(self, window: &Window) -> bool {
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        {
            window.set_confirmed_redraws(self == Self::Confirmed)
        }
        #[cfg(any(not(target_os = "macos"), gpui_accesskit))]
        {
            let _ = window;
            false
        }
    }
}
