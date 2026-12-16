//! Main-thread AppKit accessibility peer for the pinned 0.2.2 GPUI view.
use crate::value_range::{Adjust, GlassValueRange, Input};
use gpui::{App, AsyncWindowContext, Axis, Bounds, FocusHandle, Pixels, Window};
use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use std::{ffi::c_void, ptr::NonNull};

unsafe extern "C" {
    fn gpg_slider_new(
        host: *mut c_void,
        incrementor: bool,
        context: *mut c_void,
        action: extern "C" fn(*mut c_void, i32, f64),
    ) -> *mut c_void;
    fn gpg_slider_update(
        peer: *mut c_void,
        label: *const u8,
        length: usize,
        x: f64,
        y: f64,
        w: f64,
        h: f64,
        min: f64,
        max: f64,
        value: f64,
        enabled: bool,
        focused: bool,
        splitter: bool,
        vertical: bool,
    );
    fn gpg_slider_drop(peer: *mut c_void);

}

struct Action {
    window: AsyncWindowContext,
    focus: FocusHandle,
    adjust: Adjust,
}

extern "C" fn perform(context: *mut c_void, operation: i32, value: f64) {
    // Clone before entering GPUI. The callback may remove its own slider.
    let action = unsafe { &*(context.cast::<Action>()) };
    let (mut window, focus, adjust) = (
        action.window.clone(),
        action.focus.clone(),
        action.adjust.clone(),
    );
    let _ = window.update(|window, cx| match operation {
        0 => window.focus(&focus),
        1 => adjust(Input::Key("up"), window, cx),
        2 => adjust(Input::Key("down"), window, cx),
        3 if value.is_finite() => adjust(Input::Set(value), window, cx),
        _ => (),
    });
}

// A divider's limits can coincide during layout. Its accessible value is
// still meaningful, even though it has no adjustable span at that size.
pub(super) enum Scale {
    Control(GlassValueRange),
    Splitter {
        min: Pixels,
        max: Pixels,
        travel: Axis,
    },
}

impl From<GlassValueRange> for Scale {
    fn from(value: GlassValueRange) -> Self {
        Self::Control(value)
    }
}

pub(super) struct Peer {
    view: NonNull<c_void>,
    action: Box<Action>,
}

impl Peer {
    pub fn new(window: &Window, cx: &App, focus: FocusHandle, adjust: Adjust) -> Option<Self> {
        Self::numeric(window, cx, focus, adjust, false)
    }

    pub fn incrementor(
        window: &Window,
        cx: &App,
        focus: FocusHandle,
        adjust: Adjust,
    ) -> Option<Self> {
        Self::numeric(window, cx, focus, adjust, true)
    }

    fn numeric(
        window: &Window,
        cx: &App,
        focus: FocusHandle,
        adjust: Adjust,
        incrementor: bool,
    ) -> Option<Self> {
        let RawWindowHandle::AppKit(host) = HasWindowHandle::window_handle(window).ok()?.as_raw()
        else {
            return None;
        };
        let mut action = Box::new(Action {
            window: window.to_async(cx),
            focus,
            adjust,
        });
        let view = unsafe {
            gpg_slider_new(
                host.ns_view.as_ptr(),
                incrementor,
                (&mut *action as *mut Action).cast(),
                perform,
            )
        };
        Some(Self {
            view: NonNull::new(view)?,
            action,
        })
    }
    pub fn update(
        &mut self,
        label: &str,
        bounds: Bounds<Pixels>,
        scale: impl Into<Scale>,
        value: f64,
        enabled: bool,
        focused: bool,
        adjust: Adjust,
    ) {
        self.action.adjust = adjust;
        let number = |px: Pixels| f64::from(f32::from(px));
        let (min, max, splitter, vertical) = match scale.into() {
            Scale::Control(range) => (range.min, range.max, false, false),
            // AppKit describes the direction of the rule, perpendicular to travel.
            Scale::Splitter { min, max, travel } => {
                (number(min), number(max), true, travel == Axis::Horizontal)
            }
        };
        unsafe {
            gpg_slider_update(
                self.view.as_ptr(),
                label.as_ptr(),
                label.len(),
                number(bounds.origin.x),
                number(bounds.origin.y),
                number(bounds.size.width),
                number(bounds.size.height),
                min,
                max,
                value,
                enabled,
                focused,
                splitter,
                vertical,
            )
        }
    }
}

impl Drop for Peer {
    fn drop(&mut self) {
        unsafe { gpg_slider_drop(self.view.as_ptr()) }
    }
}
