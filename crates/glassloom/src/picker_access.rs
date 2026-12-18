//! Accessibility peer for the Metal preview's GPUI revision.
use super::picker::SelectAction;
use gpui::{App, AsyncWindowContext, Bounds, FocusHandle, Pixels, SharedString, Window};
use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use std::{ffi::c_void, ptr::NonNull};

#[repr(C)]
struct Rect {
    x: f64,
    y: f64,
    width: f64,
    height: f64,
}

impl From<Bounds<Pixels>> for Rect {
    fn from(b: Bounds<Pixels>) -> Self {
        let n = |p: Pixels| f64::from(f32::from(p));
        Self {
            x: n(b.origin.x),
            y: n(b.origin.y),
            width: n(b.size.width),
            height: n(b.size.height),
        }
    }
}
pub(super) fn system_color(dark: bool, ring: bool) -> u32 {
    unsafe { gpg_picker_color(dark, ring) }
}

pub(super) fn pointer_takes_focus() -> bool {
    unsafe { gpg_picker_pointer_takes_focus() }
}

unsafe extern "C" {
    fn gpg_picker_color(dark: bool, ring: bool) -> u32;
    fn gpg_picker_pointer_takes_focus() -> bool;
    fn gpg_picker_new(
        host: *mut c_void,
        context: *mut c_void,
        action: extern "C" fn(*mut c_void, usize),
    ) -> *mut c_void;
    fn gpg_picker_update(
        peer: *mut c_void,
        name: *const u8,
        len: usize,
        bounds: Rect,
        visible: Rect,
        count: usize,
        selected: usize,
        enabled: bool,
    );
    fn gpg_picker_commit(peer: *mut c_void, focused: bool, cursor: usize);
    fn gpg_picker_choice(
        peer: *mut c_void,
        index: usize,
        name: *const u8,
        len: usize,
        enabled: bool,
    );
    fn gpg_picker_drop(peer: *mut c_void);
}
struct Action {
    window: AsyncWindowContext,
    select: SelectAction,
    focus: FocusHandle,
}
extern "C" fn perform(context: *mut c_void, index: usize) {
    // GPUI callbacks may unmount their own picker. Copy the handles before calling into the host.
    let action = unsafe { &*context.cast::<Action>() };
    let (mut window, select, focus) = (
        action.window.clone(),
        action.select.clone(),
        action.focus.clone(),
    );
    let _ = window.update(|w, cx| {
        if index == usize::MAX {
            w.focus(&focus);
        } else {
            select(index, w, cx);
        }
    });
}
pub(super) struct Peer {
    view: NonNull<c_void>,
    action: Box<Action>,
}
impl Peer {
    pub fn new(w: &Window, cx: &App, select: SelectAction, focus: FocusHandle) -> Option<Self> {
        let RawWindowHandle::AppKit(host) = HasWindowHandle::window_handle(w).ok()?.as_raw() else {
            return None;
        };
        let mut action = Box::new(Action {
            window: w.to_async(cx),
            select,
            focus,
        });
        let view = unsafe {
            gpg_picker_new(
                host.ns_view.as_ptr(),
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
        labels: &[SharedString],
        selected: usize,
        cursor: usize,
        enabled: &[bool],
        focused: bool,
        bounds: Bounds<Pixels>,
        visible: Bounds<Pixels>,
        select: SelectAction,
    ) {
        self.action.select = select;
        unsafe {
            gpg_picker_update(
                self.view.as_ptr(),
                label.as_ptr(),
                label.len(),
                bounds.into(),
                visible.into(),
                labels.len(),
                selected,
                enabled.iter().any(|&value| value),
            );
            for (i, name) in labels.iter().enumerate() {
                gpg_picker_choice(self.view.as_ptr(), i, name.as_ptr(), name.len(), enabled[i]);
            }
            gpg_picker_commit(self.view.as_ptr(), focused, cursor);
        }
    }
}
impl Drop for Peer {
    fn drop(&mut self) {
        unsafe { gpg_picker_drop(self.view.as_ptr()) }
    }
}
