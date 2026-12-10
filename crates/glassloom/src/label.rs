//! The title remains the accessible name in every presentation.
use gpui::{App, ElementId, SharedString, Window, WindowAppearance, div, prelude::*, px, rgba};

#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub enum GlassLabelStyle {
    #[default]
    TitleAndIcon,
    TitleOnly,
    IconOnly,
}

/// A noninteractive label with a host-supplied decorative icon.
/// Give it a stable ID and a descriptive title even in icon-only layouts.
#[derive(IntoElement)]
pub struct GlassLabel {
    id: ElementId,
    title: SharedString,
    icon: gpui::AnyElement,
    style: GlassLabelStyle,
}

impl GlassLabel {
    pub fn new(
        id: impl Into<ElementId>,
        title: impl Into<SharedString>,
        icon: impl IntoElement,
    ) -> Self {
        Self {
            id: id.into(),
            title: title.into(),
            icon: icon.into_any_element(),
            style: GlassLabelStyle::default(),
        }
    }

    pub fn style(mut self, style: GlassLabelStyle) -> Self {
        self.style = style;
        self
    }
}

impl RenderOnce for GlassLabel {
    fn render(self, window: &mut Window, _: &mut App) -> impl IntoElement {
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let label = div()
            .id(self.id)
            .relative()
            .flex()
            .flex_none()
            .items_center()
            .gap(px(8.))
            .text_size(px(13.))
            .line_height(px(16.))
            .text_color(rgba(if dark { 0xffffffd9 } else { 0x000000d9 }))
            .when(self.style != GlassLabelStyle::TitleOnly, |el| {
                el.child(self.icon)
            })
            .when(self.style != GlassLabelStyle::IconOnly, |el| {
                el.child(self.title.clone())
            });
        accessible_text(label, self.title)
    }
}

/// A static text run inheriting its container's typography, with the same
/// accessible value on macOS and the AccessKit port.
#[derive(IntoElement)]
pub struct GlassText {
    id: ElementId,
    value: SharedString,
}

impl GlassText {
    pub fn new(id: impl Into<ElementId>, value: impl Into<SharedString>) -> Self {
        Self {
            id: id.into(),
            value: value.into(),
        }
    }
}

impl RenderOnce for GlassText {
    fn render(self, _: &mut Window, _: &mut App) -> impl IntoElement {
        let text = div().id(self.id).relative().child(self.value.clone());
        accessible_text(text, self.value)
    }
}

fn accessible_text(
    label: gpui::Stateful<gpui::Div>,
    title: SharedString,
) -> gpui::Stateful<gpui::Div> {
    #[cfg(gpui_accesskit)]
    let label = label.role(gpui::Role::Label).aria_value(title);
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    let label = label.child(
        gpui::canvas(
            |_, _, _| (),
            move |bounds, _, w, cx| {
                let peer = w.use_keyed_state("label-ax", cx, |w, _| access::Peer::new(w));
                if let Some(peer) = peer.read(cx) {
                    peer.update(&title, bounds.intersect(&w.content_mask().bounds));
                }
            },
        )
        .absolute()
        .inset_0()
        .size_full(),
    );
    #[cfg(target_os = "windows")]
    let label = {
        use crate::windows_access::*;
        let mut node = Node::new(Role::Label);
        node.set_value(title.to_string());
        label.child(control(None, None, node, None, |_, _, _| {}))
    };
    #[cfg(all(
        not(any(target_os = "macos", target_os = "windows")),
        not(gpui_accesskit)
    ))]
    let _ = title;
    label
}

#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
mod access {
    use gpui::{Bounds, Pixels, Window};
    use raw_window_handle::{HasWindowHandle, RawWindowHandle};
    use std::{ffi::c_void, ptr::NonNull};

    unsafe extern "C" {
        fn glass_label_new(host: *mut c_void) -> *mut c_void;
        fn glass_label_update(peer: *mut c_void, title: *const u8, length: usize, rect: *const f64);
        fn glass_label_drop(peer: *mut c_void);
    }

    pub(super) struct Peer(NonNull<c_void>);

    impl Peer {
        pub fn new(window: &Window) -> Option<Self> {
            let RawWindowHandle::AppKit(host) =
                HasWindowHandle::window_handle(window).ok()?.as_raw()
            else {
                return None;
            };
            NonNull::new(unsafe { glass_label_new(host.ns_view.as_ptr()) }).map(Self)
        }
        pub fn update(&self, title: &str, bounds: Bounds<Pixels>) {
            let rect = [
                bounds.origin.x,
                bounds.origin.y,
                bounds.size.width,
                bounds.size.height,
            ]
            .map(|v| f64::from(f32::from(v)));
            unsafe {
                glass_label_update(self.0.as_ptr(), title.as_ptr(), title.len(), rect.as_ptr())
            }
        }
    }
    impl Drop for Peer {
        fn drop(&mut self) {
            unsafe { glass_label_drop(self.0.as_ptr()) }
        }
    }
}
