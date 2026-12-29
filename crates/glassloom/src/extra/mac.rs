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

// GPUI queues makeKeyAndOrderFront on the foreground executor. Opening a
// popup before the key-window notification loses both the menu and its
// return focus. Only wait on the transition from an inactive owner.
pub(super) fn when_key(
    activate: impl Fn(&mut Window, &mut App) + 'static,
) -> impl FnMut(&mut Window, &mut App) {
    use gpui::{AppContext, Subscription};
    use std::{
        rc::Rc,
        time::{Duration, Instant},
    };

    let activate = Rc::new(activate);
    let mut pending = None;
    move |w, cx| {
        // A new press supersedes a pending activation. Dropping the status
        // item also drops this observer, including when AppKit refused focus.
        pending.take();
        if w.is_window_active() {
            activate(w, cx);
            return;
        }
        let pressed = Instant::now();
        let activate = Rc::downgrade(&activate);
        pending = Some(cx.new(|cx| {
            Some(
                cx.observe_window_activation(w, move |once: &mut Option<Subscription>, w, cx| {
                    // Never replay a denied click on a later trip back to this app.
                    if once.take().is_some()
                        && w.is_window_active()
                        && pressed.elapsed() < Duration::from_secs(1)
                        && let Some(activate) = activate.upgrade()
                    {
                        activate(w, cx);
                    }
                }),
            )
        }));
    }
}
