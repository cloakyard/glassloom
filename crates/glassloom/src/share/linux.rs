//! XDG has no general share sheet. Request a handler for a recipient-free draft.
use super::{GlassShareItem, GlassShareResult};
use ashpd::desktop::{ResponseError, open_uri::OpenFileRequest};
use gpui::{App, Task};

fn draft(item: &GlassShareItem) -> String {
    // mailto uses %20 for spaces. A literal '+' must survive decoding too.
    let fields = url::form_urlencoded::Serializer::new(String::new())
        .append_pair("subject", item.title())
        .append_pair("body", item.value())
        .finish()
        .replace('+', "%20");
    format!("mailto:?{fields}")
}

pub(super) fn share(item: &GlassShareItem, cx: &mut App) -> Task<GlassShareResult> {
    cx.background_executor()
        .spawn(submit(draft(item), OpenFileRequest::default()))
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
