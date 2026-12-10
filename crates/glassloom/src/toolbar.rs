//! A content toolbar with leading content and trailing actions.
use gpui::{AnyElement, App, ElementId, Window, div, prelude::*, px};

/// Keeps the trailing items together as a resizable window changes width.
/// Use a [`crate::GlassToolbarGroup`] for circular actions that share one glass surface.
/// System titlebar buttons and toolbar overflow are managed separately.
#[derive(IntoElement)]
pub struct GlassToolbar {
    id: ElementId,
    leading: AnyElement,
    items: Vec<AnyElement>,
}

impl GlassToolbar {
    pub fn new(id: impl Into<ElementId>, leading: impl IntoElement) -> Self {
        Self {
            id: id.into(),
            leading: leading.into_any_element(),
            items: Vec::new(),
        }
    }

    pub fn item(mut self, item: impl IntoElement) -> Self {
        self.items.push(item.into_any_element());
        self
    }
}

impl RenderOnce for GlassToolbar {
    fn render(self, _: &mut Window, _: &mut App) -> impl IntoElement {
        let bar = div()
            .id(self.id)
            .w_full()
            .h(px(52.))
            .flex_none()
            .flex()
            .pl(px(12.))
            .pr(px(4.))
            .gap(px(12.))
            .items_center();
        #[cfg(gpui_accesskit)]
        let bar = bar.role(gpui::Role::Toolbar);
        let items = div()
            .relative()
            .flex_none()
            .flex()
            .items_center()
            .gap(px(8.));
        #[cfg(target_os = "macos")]
        let items = if self.items.is_empty() {
            items
        } else {
            items.child(titlebar::area())
        };
        bar.child(
            div()
                .flex_1()
                .min_w_0()
                .overflow_hidden()
                .child(self.leading),
        )
        .child(items.children(self.items))
    }
}

#[cfg(target_os = "macos")]
mod titlebar {
    use gpui::{Bounds, Pixels, Window, canvas, prelude::*};
    use raw_window_handle::{HasWindowHandle, RawWindowHandle};
    use std::{ffi::c_void, ptr::NonNull};

    unsafe extern "C" {
        fn glass_toolbar_area_new(host: *mut c_void) -> *mut c_void;
        fn glass_toolbar_area_update(area: *mut c_void, rect: *const f64);
        fn glass_toolbar_area_drop(area: *mut c_void);
    }

    struct Area(NonNull<c_void>);

    impl Area {
        fn new(window: &Window) -> Option<Self> {
            let RawWindowHandle::AppKit(host) =
                HasWindowHandle::window_handle(window).ok()?.as_raw()
            else {
                return None;
            };
            NonNull::new(unsafe { glass_toolbar_area_new(host.ns_view.as_ptr()) }).map(Self)
        }
        fn update(&self, bounds: Bounds<Pixels>) {
            let rect = [
                bounds.origin.x,
                bounds.origin.y,
                bounds.size.width,
                bounds.size.height,
            ]
            .map(|v| f64::from(f32::from(v)));
            unsafe { glass_toolbar_area_update(self.0.as_ptr(), rect.as_ptr()) }
        }
    }

    impl Drop for Area {
        fn drop(&mut self) {
            unsafe { glass_toolbar_area_drop(self.0.as_ptr()) }
        }
    }

    pub(super) fn area() -> impl IntoElement {
        canvas(
            |_, _, _| (),
            |bounds, _, w, cx| {
                let area = w.use_keyed_state("glass-toolbar-titlebar", cx, |w, _| Area::new(w));
                if let Some(area) = area.read(cx) {
                    area.update(bounds.intersect(&w.content_mask().bounds));
                }
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }
}
