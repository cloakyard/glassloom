use super::{GlassShareItem, GlassShareResult};
use futures_channel::oneshot;
use gpui::{App, Task, Window};
use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use std::ffi::c_void;

type Reply = oneshot::Sender<GlassShareResult>;

unsafe extern "C" {
    fn glass_show_share_picker(
        view: *mut c_void,
        bytes: *const u8,
        len: usize,
        web: bool,
        anchor: *const f64,
        context: *mut c_void,
        complete: extern "C" fn(*mut c_void, bool),
    ) -> bool;
}

extern "C" fn complete(context: *mut c_void, chosen: bool) {
    // The delegate consumes its context once, including on view teardown.
    let tx = unsafe { Box::from_raw(context.cast::<Reply>()) };
    let _ = tx.send(if chosen {
        GlassShareResult::HandedOff
    } else {
        GlassShareResult::Cancelled
    });
}

pub(super) fn share(
    item: &GlassShareItem,
    anchor: Option<gpui::Bounds<gpui::Pixels>>,
    w: &mut Window,
    cx: &mut App,
) -> Task<GlassShareResult> {
    let Some(RawWindowHandle::AppKit(host)) =
        HasWindowHandle::window_handle(w).ok().map(|h| h.as_raw())
    else {
        return Task::ready(GlassShareResult::Unavailable);
    };
    let (tx, rx) = oneshot::channel::<GlassShareResult>();
    let context = Box::into_raw(Box::new(tx));
    let value = item.value();
    let rect = anchor.map(|bounds| {
        [
            bounds.origin.x,
            bounds.origin.y,
            bounds.size.width,
            bounds.size.height,
        ]
        .map(|v| f32::from(v) as f64)
    });
    // AppKit copies the bytes synchronously. A false return leaves ownership here.
    if !unsafe {
        glass_show_share_picker(
            host.ns_view.as_ptr(),
            value.as_ptr(),
            value.len(),
            item.is_url(),
            rect.as_ref().map_or(std::ptr::null(), |r| r.as_ptr()),
            context.cast(),
            complete,
        )
    } {
        drop(unsafe { Box::from_raw(context) });
        return Task::ready(GlassShareResult::Unavailable);
    }
    cx.spawn(async move |_| rx.await.unwrap_or(GlassShareResult::Failed))
}
