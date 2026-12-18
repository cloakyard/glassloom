//! Use the GPUI window's message pump. The subclass never holds a borrowed
//! Rust pointer and never invokes the application from inside a Win32 callback.
use async_channel::Sender;
use gpui::{App, Task, Window};
use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use std::{
    cell::RefCell,
    collections::HashMap,
    io,
    sync::atomic::{AtomicU32, Ordering},
};
use windows::{
    Win32::{
        Foundation::{HWND, LPARAM, LRESULT, WPARAM},
        UI::{
            Shell::{
                DefSubclassProc, NIF_ICON, NIF_MESSAGE, NIF_TIP, NIM_ADD, NIM_DELETE,
                NOTIFYICONDATAW, RemoveWindowSubclass, SetWindowSubclass, Shell_NotifyIconW,
            },
            WindowsAndMessaging::{
                IDI_APPLICATION, LoadIconW, RegisterWindowMessageW, WM_LBUTTONUP, WM_NCDESTROY,
                WM_RBUTTONUP,
            },
        },
    },
    core::w,
};

struct Icon {
    data: NOTIFYICONDATAW,
    restart: u32,
    send: Sender<()>,
}

thread_local! {
    static ICONS: RefCell<HashMap<usize,Icon>> = RefCell::default();
}

pub(super) struct Registration {
    hwnd: HWND,
    id: usize,
}

fn remove(hwnd: HWND, id: usize) {
    let icon = ICONS.with(|icons| icons.borrow_mut().remove(&id));
    if let Some(icon) = icon {
        unsafe {
            let _ = RemoveWindowSubclass(hwnd, Some(callback), id);
            let _ = Shell_NotifyIconW(NIM_DELETE, &icon.data);
        }
    }
}

impl Drop for Registration {
    fn drop(&mut self) {
        remove(self.hwnd, self.id)
    }
}

unsafe extern "system" fn callback(
    hwnd: HWND,
    msg: u32,
    wparam: WPARAM,
    lparam: LPARAM,
    id: usize,
    message: usize,
) -> LRESULT {
    if msg == WM_NCDESTROY {
        remove(hwnd, id);
    } else if msg as usize == message && wparam.0 == id {
        if matches!(lparam.0 as u32, WM_LBUTTONUP | WM_RBUTTONUP) {
            ICONS.with(|icons| {
                if let Some(icon) = icons.borrow().get(&id) {
                    let _ = icon.send.try_send(());
                }
            });
        }
        return LRESULT(0);
    } else if msg >= 0xc000 {
        // Copy before calling Shell, which can reenter this message pump.
        let data = ICONS.with(|icons| {
            icons
                .borrow()
                .get(&id)
                .filter(|i| i.restart == msg)
                .map(|i| i.data)
        });
        if let Some(data) = data {
            let _ = unsafe { Shell_NotifyIconW(NIM_ADD, &data) };
        }
    }
    unsafe { DefSubclassProc(hwnd, msg, wparam, lparam) }
}

fn add(title: String, send: Sender<()>, w: &Window) -> io::Result<Registration> {
    static NEXT: AtomicU32 = AtomicU32::new(0x474c0001);
    let Ok(handle) = HasWindowHandle::window_handle(w) else {
        return Err(io::ErrorKind::Unsupported.into());
    };
    let RawWindowHandle::Win32(host) = handle.as_raw() else {
        return Err(io::ErrorKind::Unsupported.into());
    };
    let hwnd = HWND(host.hwnd.get() as *mut _);
    let id = NEXT.fetch_add(1, Ordering::Relaxed);
    let message = unsafe { RegisterWindowMessageW(w!("Glassloom.StatusItem")) };
    let restart = unsafe { RegisterWindowMessageW(w!("TaskbarCreated")) };
    if message == 0 || restart == 0 {
        return Err(io::Error::last_os_error());
    }
    let mut tip = [0u16; 128];
    for (slot, unit) in tip.iter_mut().zip(title.encode_utf16()) {
        *slot = unit;
    }
    let data = NOTIFYICONDATAW {
        cbSize: std::mem::size_of::<NOTIFYICONDATAW>() as u32,
        hWnd: hwnd,
        uID: id,
        uFlags: NIF_MESSAGE | NIF_ICON | NIF_TIP,
        uCallbackMessage: message,
        hIcon: unsafe { LoadIconW(None, IDI_APPLICATION) }.map_err(io::Error::other)?,
        szTip: tip,
        ..Default::default()
    };
    let id = id as usize;
    if !unsafe { SetWindowSubclass(hwnd, Some(callback), id, message as usize) }.as_bool() {
        return Err(io::Error::other("Cannot attach notification callback"));
    }
    ICONS.with(|icons| {
        icons.borrow_mut().insert(
            id,
            Icon {
                data,
                restart,
                send,
            },
        )
    });
    let registration = Registration { hwnd, id };
    if !unsafe { Shell_NotifyIconW(NIM_ADD, &data) }.as_bool() {
        return Err(io::Error::other("No Windows notification area"));
    }
    Ok(registration)
}

pub(super) fn register(
    title: String,
    send: Sender<()>,
    w: &mut Window,
    _: &mut App,
) -> Task<io::Result<Registration>> {
    Task::ready(add(title, send, w))
}
