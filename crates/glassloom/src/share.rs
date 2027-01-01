//! Review a snapshot before copying it or asking the desktop to share it.
use crate::{
    GlassButton, GlassImage, GlassMaterialThickness, GlassPresentation, GlassPresentationDetent,
};
use gpui::{
    AnyElement, App, ClipboardItem, ElementId, FocusHandle, FontWeight, SharedString, Task, Window,
    div, prelude::*, px,
};
use std::{
    cell::{Cell, RefCell},
    rc::Rc,
};

mod fallback;
#[cfg(all(target_os = "linux", gpui_accesskit))]
mod linux;
#[cfg(target_os = "macos")]
mod mac;
#[cfg(target_os = "windows")]
mod windows;

/// Display metadata only. Sharing the item never attaches either bitmap.
#[derive(Clone)]
pub struct GlassSharePreview {
    title: SharedString,
    image: Option<GlassImage>,
    icon: Option<GlassImage>,
}

impl GlassSharePreview {
    pub fn new(title: impl Into<SharedString>) -> Self {
        Self {
            title: title.into(),
            image: None,
            icon: None,
        }
    }

    pub fn image(mut self, image: GlassImage) -> Self {
        self.image = Some(image);
        self
    }

    /// When both are supplied, the compact review uses the icon.
    pub fn icon(mut self, icon: GlassImage) -> Self {
        self.icon = Some(icon);
        self
    }
}

/// One UTF-8 text selection or absolute HTTP(S) link.
#[derive(Clone)]
pub struct GlassShareItem {
    value: SharedString,
    web: bool,
    preview: GlassSharePreview,
}

impl GlassShareItem {
    /// Reject empty selections and embedded NULs. Preserve whitespace on copy.
    pub fn text(text: impl Into<SharedString>) -> Option<Self> {
        let value = text.into();
        if value.trim().is_empty() || value.contains('\0') {
            return None;
        }
        Some(Self {
            value,
            web: false,
            preview: GlassSharePreview::new("Text"),
        })
    }

    /// Reject credentials, non-web schemes and malformed URLs. Preview and
    /// share the same canonical URL, including any query or fragment.
    pub fn url(address: &str) -> Option<Self> {
        if address.chars().any(char::is_control) {
            return None;
        }
        let url = url::Url::parse(address).ok()?;
        if !matches!(url.scheme(), "http" | "https")
            || !url.username().is_empty()
            || url.password().is_some()
        {
            return None;
        }
        Some(Self {
            preview: GlassSharePreview::new(url.host_str()?.to_owned()),
            value: url.to_string().into(),
            web: true,
        })
    }

    pub fn preview(mut self, mut preview: GlassSharePreview) -> Self {
        if preview.title.trim().is_empty() || preview.title.chars().any(char::is_control) {
            preview.title = self.preview.title;
        }
        self.preview = preview;
        self
    }

    pub fn title(&self) -> &str {
        &self.preview.title
    }
    pub fn value(&self) -> &str {
        &self.value
    }
    pub fn is_url(&self) -> bool {
        self.web
    }

    /// An inline review row. Keep the actual payload visible even when
    /// custom artwork and a display title are supplied.
    pub fn review(&self) -> impl IntoElement + use<> {
        let mut tile = div()
            .flex_none()
            .size(px(64.))
            .rounded(px(16.))
            .overflow_hidden()
            .flex()
            .items_center()
            .justify_center();
        tile = if let Some(art) = self.preview.icon.as_ref().or(self.preview.image.as_ref()) {
            tile.child(art.clone().preview_tile())
        } else {
            tile.child(fallback::marker(self.web))
        };
        div()
            .w_full()
            .flex()
            .items_center()
            .gap(px(16.))
            .child(tile)
            .child(
                div()
                    .flex_1()
                    .min_w_0()
                    .flex()
                    .flex_col()
                    .gap(px(3.))
                    .child(
                        div()
                            .truncate()
                            .text_size(px(18.))
                            .font_weight(FontWeight::SEMIBOLD)
                            .child(self.preview.title.clone()),
                    )
                    .child(
                        div()
                            .truncate()
                            .text_size(px(14.))
                            .opacity(0.8)
                            .child(self.value.split_whitespace().collect::<Vec<_>>().join(" ")),
                    ),
            )
    }
}

/// A handoff only means the desktop accepted the request. The user can
/// still cancel or change the recipient in another app.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
#[non_exhaustive]
pub enum GlassShareResult {
    Cancelled,
    Copied,
    HandedOff,
    Unavailable,
    Failed,
}

type Destination = Rc<dyn Fn(&GlassShareItem, &mut Window, &mut App) -> Task<GlassShareResult>>;
type Finish = Rc<dyn Fn(GlassShareResult, &mut Window, &mut App)>;

struct Review {
    item: GlassShareItem,
    label: SharedString,
    destination: Destination,
    finish: Finish,
}

/// Retain one instance per opener. Put its overlay last in the window's
/// bounded root. Clones share one review and at most one pending handoff.
#[derive(Clone)]
pub struct GlassShareLink {
    #[cfg(target_os = "macos")]
    anchor: crate::button::ButtonAnchor,
    opener: FocusHandle,
    sheet: GlassPresentation,
    review: Rc<RefCell<Option<Rc<Review>>>>,
    busy: Rc<Cell<bool>>,
    label: SharedString,
    destination: Destination,
    finish: Finish,
}

impl GlassShareLink {
    pub fn new(cx: &mut App) -> Self {
        let review = Rc::new(RefCell::new(None::<Rc<Review>>));
        let pending = review.clone();
        let sheet = GlassPresentation::sheet("Share", [GlassPresentationDetent::Height(px(204.))])
            .on_dismiss(move |w, cx| {
                let cancelled = pending.take();
                if let Some(request) = cancelled {
                    (request.finish)(GlassShareResult::Cancelled, w, cx);
                }
            });
        #[cfg(target_os = "macos")]
        let anchor = crate::button::ButtonAnchor::default();
        Self {
            #[cfg(target_os = "macos")]
            anchor: anchor.clone(),
            opener: cx.focus_handle().tab_stop(true),
            sheet,
            review,
            busy: Default::default(),
            label: if cfg!(all(target_os = "linux", gpui_accesskit)) {
                "Email draft…"
            } else {
                "Share…"
            }
            .into(),
            #[cfg(target_os = "macos")]
            destination: Rc::new(move |item, w, cx| mac::share(item, anchor.bounds(w), w, cx)),
            #[cfg(not(target_os = "macos"))]
            destination: Rc::new(system),
            finish: Rc::new(|_, _, _| {}),
        }
    }

    /// Override the system action, for example to use an app's own chooser.
    pub fn destination(
        mut self,
        label: impl Into<SharedString>,
        action: impl Fn(&GlassShareItem, &mut Window, &mut App) -> Task<GlassShareResult> + 'static,
    ) -> Self {
        self.label = label.into();
        self.destination = Rc::new(action);
        self
    }

    pub fn on_finish(
        mut self,
        handler: impl Fn(GlassShareResult, &mut Window, &mut App) + 'static,
    ) -> Self {
        self.finish = Rc::new(handler);
        self
    }

    pub fn material(mut self, thickness: GlassMaterialThickness) -> Self {
        self.sheet = self.sheet.material(thickness);
        self
    }

    pub fn strength(mut self, strength: f32) -> Self {
        self.sheet = self.sheet.strength(strength);
        self
    }

    pub fn opaque(mut self, opaque: bool) -> Self {
        self.sheet = self.sheet.opaque(opaque);
        self
    }

    pub fn is_presented(&self) -> bool {
        self.sheet.is_presented()
    }
    pub fn is_busy(&self) -> bool {
        self.busy.get()
    }
    pub fn focus_handle(&self) -> &FocusHandle {
        &self.opener
    }

    pub fn button(
        &self,
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        item: GlassShareItem,
    ) -> GlassButton {
        let link = self.clone();
        let button = GlassButton::new(id, label, move |w, cx| {
            link.present(item.clone(), w, cx);
        })
        .track_focus(&self.opener)
        .disabled(self.is_busy());
        #[cfg(target_os = "macos")]
        let button = {
            let mut button = button;
            button.anchor = Some(self.anchor.clone());
            button
        };
        button
    }

    /// Snapshot the item, destination and completion handler together.
    pub fn present(&self, item: GlassShareItem, w: &mut Window, cx: &mut App) -> bool {
        if self.is_busy() || self.is_presented() {
            return false;
        }
        self.review.replace(Some(Rc::new(Review {
            item,
            label: self.label.clone(),
            destination: self.destination.clone(),
            finish: self.finish.clone(),
        })));
        self.sheet.present(&self.opener, w, cx);
        true
    }

    pub fn dismiss(&self, w: &mut Window, cx: &mut App) {
        self.sheet.dismiss(w, cx);
    }

    fn choose(&self, request: &Rc<Review>, copy: bool, w: &mut Window, cx: &mut App) {
        if self.sheet.is_dismissing()
            || !self
                .review
                .borrow()
                .as_ref()
                .is_some_and(|r| Rc::ptr_eq(r, request))
        {
            return;
        }
        self.review.take();
        self.dismiss(w, cx);
        if copy {
            cx.write_to_clipboard(ClipboardItem::new_string(request.item.value().to_owned()));
            (request.finish)(GlassShareResult::Copied, w, cx);
            return;
        }
        self.busy.set(true);
        let task = (request.destination)(&request.item, w, cx);
        let busy = self.busy.clone();
        let finish = request.finish.clone();
        w.spawn(cx, async move |cx| {
            let outcome = task.await;
            busy.set(false);
            let _ = cx.update(|w, cx| {
                w.refresh();
                finish(outcome, w, cx);
            });
        })
        .detach();
    }

    pub fn overlay(&self, id: impl Into<ElementId>) -> AnyElement {
        let Some(request) = self.review.borrow().clone() else {
            return div().absolute().into_any_element();
        };
        let copy = self.clone();
        let cancel = self.clone();
        let open = self.clone();
        self.sheet.overlay(id, move |layout| {
            let source = request.clone();
            let label = request.label.clone();
            div()
                .size_full()
                .flex()
                .flex_col()
                .justify_center()
                .px(px(24.))
                .gap(px(22.))
                .text_color(layout.foreground)
                .child(request.item.review())
                .child(
                    div()
                        .w_full()
                        .flex()
                        .items_center()
                        .gap(px(12.))
                        .child(GlassButton::new("cancel", "Cancel", move |w, cx| {
                            cancel.sheet.cancel(w, cx)
                        }))
                        .child(div().flex_1())
                        .child(GlassButton::new("copy", "Copy", move |w, cx| {
                            copy.choose(&source, true, w, cx)
                        }))
                        .child(
                            GlassButton::new("share", label, move |w, cx| {
                                open.choose(&request, false, w, cx)
                            })
                            .prominent(true),
                        ),
                )
        })
    }
}

#[cfg(not(target_os = "macos"))]
#[allow(unused_variables)]
fn system(item: &GlassShareItem, w: &mut Window, cx: &mut App) -> Task<GlassShareResult> {
    #[cfg(all(target_os = "linux", gpui_accesskit))]
    {
        linux::share(item, w, cx)
    }
    #[cfg(target_os = "windows")]
    {
        windows::share(item, w, cx)
    }
    #[cfg(not(any(gpui_accesskit, target_os = "macos", target_os = "windows")))]
    {
        let _ = (item, w, cx);
        Task::ready(GlassShareResult::Unavailable)
    }
}
