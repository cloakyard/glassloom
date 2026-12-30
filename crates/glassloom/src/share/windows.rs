//! A Win32 GPUI window needs the HWND interop interface, not GetForCurrentView.
use super::{GlassShareItem, GlassShareResult};
use futures_channel::oneshot;
use gpui::{App, Task, Window};
use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use std::{
    sync::{Arc, Mutex},
    time::Duration,
};
use windows::{
    ApplicationModel::DataTransfer::{DataPackage, DataRequestedEventArgs, DataTransferManager},
    Foundation::{TypedEventHandler, Uri},
    Win32::{
        Foundation::{E_NOINTERFACE, HWND},
        UI::Shell::IDataTransferManagerInterop,
    },
    core::{HSTRING, Result, factory},
};

// Don't leave the last selection attached to a future share request.
struct Subscription(DataTransferManager, i64);
impl Drop for Subscription {
    fn drop(&mut self) {
        let _ = self.0.RemoveDataRequested(self.1);
    }
}

// The shell requests data when it opens, even if the user immediately
// closes it. Keep the package alive until one of its terminal events.
// Neither callback retains the package, so abandoning the task also
// unregisters both handlers.
struct PackageEvents {
    package: DataPackage,
    completed: i64,
    cancelled: i64,
}

impl Drop for PackageEvents {
    fn drop(&mut self) {
        let _ = self.package.RemoveShareCompleted(self.completed);
        let _ = self.package.RemoveShareCanceled(self.cancelled);
    }
}

impl PackageEvents {
    fn subscribe(package: DataPackage) -> Result<(Self, oneshot::Receiver<GlassShareResult>)> {
        let (tx, rx) = oneshot::channel();
        let reply = Arc::new(Mutex::new(Some(tx)));
        let finish = |result| {
            let reply = reply.clone();
            move || {
                let tx = reply.lock().unwrap().take();
                if let Some(tx) = tx {
                    let _ = tx.send(result);
                }
                Ok(())
            }
        };
        let complete = finish(GlassShareResult::HandedOff);
        let cancel = finish(GlassShareResult::Cancelled);
        let completed = package.ShareCompleted(&TypedEventHandler::new(move |_, _| complete()))?;
        let cancelled = match package.ShareCanceled(&TypedEventHandler::new(move |_, _| cancel())) {
            Ok(token) => token,
            Err(error) => {
                let _ = package.RemoveShareCompleted(completed);
                return Err(error);
            }
        };
        Ok((
            Self {
                package,
                completed,
                cancelled,
            },
            rx,
        ))
    }
}

fn fill(package: &DataPackage, title: &str, value: &str, web: bool) -> Result<()> {
    package.Properties()?.SetTitle(&HSTRING::from(title))?;
    let text = HSTRING::from(value);
    package.SetText(&text)?;
    // A destination can prefer the typed URL. Only offer that second
    // representation when it matches the reviewed text exactly.
    if web
        && let Ok(uri) = Uri::CreateUri(&text)
        && uri.AbsoluteUri().is_ok_and(|v| v == text)
        && uri.RawUri().is_ok_and(|v| v == text)
    {
        package.SetWebLink(&uri)?;
    }
    Ok(())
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
            let package = args.ok()?.Request()?.Data()?;
            fill(&package, &title, &value, web)?;
            // Older shells without both events can only acknowledge intake.
            let pending = match PackageEvents::subscribe(package) {
                Ok(events) => Some(events),
                Err(error) if error.code() == E_NOINTERFACE => None,
                Err(error) => return Err(error),
            };
            let _ = tx.send(pending);
            Ok(())
        });
    let token = manager.DataRequested(&handler)?;
    let subscription = Subscription(manager, token);
    unsafe { interop.ShowShareUIForWindow(hwnd)? };
    let timeout = cx.background_executor().timer(Duration::from_secs(30));
    Ok(cx.spawn(async move |cx| {
        let request = futures_lite::future::or(async { rx.await.ok() }, async {
            timeout.await;
            None
        })
        .await;
        drop(subscription);
        let (events, outcome) = match request {
            None => return GlassShareResult::Failed,
            Some(None) => return GlassShareResult::HandedOff,
            Some(Some(pending)) => pending,
        };
        // A crashed shell must not disable Share indefinitely. A missing
        // terminal event is not evidence that the user chose a destination.
        let timeout = cx.background_executor().timer(Duration::from_secs(300));
        let result = futures_lite::future::or(
            async { outcome.await.unwrap_or(GlassShareResult::Failed) },
            async {
                timeout.await;
                GlassShareResult::Failed
            },
        )
        .await;
        drop(events);
        result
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

#[cfg(test)]
mod tests {
    use super::*;
    use windows::ApplicationModel::DataTransfer::StandardDataFormats;

    #[test]
    fn winrt_readback_preserves_reviewed_text_and_typed_links() -> Result<()> {
        let cases: Vec<serde_json::Value> =
            serde_json::from_str(include_str!("../../tests/share-items.json")).unwrap();
        let suffixes = [
            "tag[]=a&tag[]=b",
            "filter=a|b",
            "literal=%",
            "encoded=%5B1%5D",
        ];
        let mut typed = 0;
        let mut checked = 0;
        let accepted = cases.iter().filter_map(|sample| {
            Some((
                sample["value"].as_str()?.to_owned(),
                sample["url"].is_string(),
            ))
        });
        let queries = suffixes.map(|q| (format!("https://example.invalid/?{q}"), true));
        for (ref address, web) in accepted.chain(queries) {
            let value = address.as_str();
            let package = DataPackage::new()?;
            fill(&package, "Postcard", value, web)?;
            let view = package.GetView()?;
            assert_eq!(view.Properties()?.Title()?, "Postcard");
            assert_eq!(view.GetTextAsync()?.join()?, value);
            let has_link = view.Contains(&StandardDataFormats::WebLink()?)?;
            // Ordinary URLs and already escaped queries retain the typed format.
            if value == "https://lagoon.invalid/path%40home#still"
                || value == "https://example.invalid/?encoded=%5B1%5D"
            {
                assert!(has_link);
            }
            if has_link {
                assert!(web);
                let link = view.GetWebLinkAsync()?.join()?;
                assert_eq!(link.RawUri()?, value);
                assert_eq!(link.AbsoluteUri()?, value);
                typed += 1;
            }
            println!("item {checked} web {web} typed {has_link}");
            checked += 1;
        }
        assert_eq!(checked, 11);
        assert!(typed > 0);
        println!("Verified {checked} approved strings and {typed} typed links");
        Ok(())
    }
}
