//! XDG has no general share sheet. Request a handler for a recipient-free draft.
use super::{GlassShareItem, GlassShareResult};
use ashpd::desktop::{ResponseError, open_uri::OpenFileRequest};
use gpui::{App, Task, Window};
use raw_window_handle::{HasWindowHandle, RawWindowHandle};

fn draft(item: &GlassShareItem) -> String {
    // mailto uses %20 for spaces. A literal '+' must survive decoding too.
    let fields = url::form_urlencoded::Serializer::new(String::new())
        .append_pair("subject", item.title())
        .append_pair("body", item.value())
        .finish()
        .replace('+', "%20");
    format!("mailto:?{fields}")
}

// The portal needs the initiating window, even when another has become
// active by the time it opens. A Wayland surface requires an exported
// token, never the pointer or an unrelated XWayland id.
fn parent(handle: RawWindowHandle) -> Option<ashpd::WindowIdentifier> {
    let xid = match handle {
        RawWindowHandle::Xlib(host) if host.window != 0 => host.window,
        RawWindowHandle::Xcb(host) => host.window.get().into(),
        _ => return None,
    };
    Some(ashpd::WindowIdentifier::from_xid(xid))
}

pub(super) fn share(item: &GlassShareItem, w: &mut Window, cx: &mut App) -> Task<GlassShareResult> {
    let identifier = HasWindowHandle::window_handle(w)
        .ok()
        .and_then(|handle| parent(handle.as_raw()));
    let request = OpenFileRequest::default().identifier(identifier);
    cx.background_executor().spawn(submit(draft(item), request))
}

async fn submit(draft: String, request: OpenFileRequest) -> GlassShareResult {
    let Ok(uri) = ashpd::Uri::parse(&draft) else {
        return GlassShareResult::Failed;
    };
    let result = request
        .ask(true)
        .send_uri(&uri)
        .await
        .and_then(|r| r.response());
    match result {
        Ok(()) => GlassShareResult::HandedOff,
        Err(ashpd::Error::Response(ResponseError::Cancelled)) => GlassShareResult::Cancelled,
        Err(ashpd::Error::Response(_)) => GlassShareResult::Failed,
        Err(_) => GlassShareResult::Unavailable,
    }
}

#[cfg(test)]
mod tests;
