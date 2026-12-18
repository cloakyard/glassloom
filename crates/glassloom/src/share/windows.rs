//! A Win32 GPUI window needs the HWND interop interface, not GetForCurrentView.
use super::{GlassShareItem, GlassShareResult};
use futures_channel::oneshot;
use gpui::{App, Task, Window};
use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use std::{sync::Mutex, time::Duration};
use windows::{
    ApplicationModel::DataTransfer::{DataRequestedEventArgs, DataTransferManager},
    Foundation::{TypedEventHandler, Uri},
    Win32::{Foundation::HWND, UI::Shell::IDataTransferManagerInterop},
    core::{HSTRING, Result, factory},
};

// Don't leave the last selection attached to a future share request.
struct Subscription(DataTransferManager, i64);
impl Drop for Subscription {
    fn drop(&mut self) {
        let _ = self.0.RemoveDataRequested(self.1);
    }
}

fn open(hwnd: HWND, item: &GlassShareItem, cx: &mut App) -> Result<Task<GlassShareResult>> {
    let interop = factory::<DataTransferManager, IDataTransferManagerInterop>()?;
    let manager: DataTransferManager = unsafe { interop.GetForWindow(hwnd)? };
    let (title, value, web) = (
        item.title().to_owned(),
        item.value().to_owned(),
        item.is_url(),
    );
    let (tx, rx) = oneshot::channel();
    // Claim the request once and release the lock before calling back into WinRT.
    let reply = Mutex::new(Some(tx));
    let handler =
        TypedEventHandler::<DataTransferManager, DataRequestedEventArgs>::new(move |_, args| {
            let Some(tx) = reply.lock().unwrap().take() else {
                return Ok(());
            };
            let result = (|| -> Result<()> {
                let package = args.ok()?.Request()?.Data()?;
                package
                    .Properties()?
                    .SetTitle(&HSTRING::from(title.as_str()))?;
                let text = HSTRING::from(value.as_str());
                package.SetText(&text)?;
                if web {
                    package.SetWebLink(&Uri::CreateUri(&text)?)?;
                }
                Ok(())
            })();
            let _ = tx.send(result.is_ok());
            result
        });
    let token = manager.DataRequested(&handler)?;
    let subscription = Subscription(manager, token);
    unsafe { interop.ShowShareUIForWindow(hwnd)? };
    // Windows reports the data request, not a later dismissal of its flyout.
    let timeout = cx.background_executor().timer(Duration::from_secs(30));
    Ok(cx.spawn(async move |_| {
        let result = futures_lite::future::or(async { rx.await.unwrap_or(false) }, async {
            timeout.await;
            false
        })
        .await;
        drop(subscription);
        if result {
            GlassShareResult::HandedOff
        } else {
            GlassShareResult::Failed
        }
    }))
}

pub(super) fn share(item: &GlassShareItem, w: &mut Window, cx: &mut App) -> Task<GlassShareResult> {
    if let Ok(handle) = HasWindowHandle::window_handle(w)
        && let RawWindowHandle::Win32(host) = handle.as_raw()
        && let Ok(task) = open(HWND(host.hwnd.get() as *mut _), item, cx)
    {
        return task;
    }
    Task::ready(GlassShareResult::Unavailable)
}
