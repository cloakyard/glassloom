use async_channel::Sender;
use gpui::{App, Task, Window};
use std::{ffi::c_void, io, ptr::NonNull};

unsafe extern "C" {
    fn glass_status_create(
        bytes: *const u8,
        len: usize,
        context: *const c_void,
        press: extern "C" fn(*const c_void),
    ) -> *mut c_void;
    fn glass_status_remove(item: *mut c_void);
}

extern "C" fn press(context: *const c_void) {
    // Registration owns this stable box until the target is detached.
    let _ = unsafe { &*context.cast::<Sender<()>>() }.try_send(());
}
pub(super) struct Registration {
    item: NonNull<c_void>,
    _sender: Box<Sender<()>>,
}

impl Drop for Registration {
    fn drop(&mut self) {
        unsafe { glass_status_remove(self.item.as_ptr()) }
    }
}

pub(super) fn register(
    title: String,
    send: Sender<()>,
    _: &mut Window,
    _: &mut App,
) -> Task<io::Result<Registration>> {
    let send = Box::new(send);
    let item = unsafe {
        glass_status_create(
            title.as_ptr(),
            title.len(),
            std::ptr::from_ref(&*send).cast(),
            press,
        )
    };
    Task::ready(
        NonNull::new(item)
            .map(|item| Registration {
                item,
                _sender: send,
            })
            .ok_or_else(|| io::Error::other("No AppKit status item")),
    )
}
