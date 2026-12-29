//! A content toolbar with leading content and trailing actions.
mod adaptive;
mod defaults;
use crate::GlassLayoutDirection;
pub use adaptive::{
    GlassAdaptiveToolbar, GlassControlGroup, GlassToolbarAction, GlassToolbarMetrics,
    GlassToolbarSpacer,
};
use defaults::DefaultSlot;
pub use defaults::{GlassDefaultToolbarItem, GlassToolbarPlacement};
use gpui::{AnyElement, App, ElementId, Window, div, prelude::*, px};

/// Resolve the toolbar policy once. A bar can override the strength of
/// individual groups, but must never undo a group's request for opacity.
#[derive(Clone, Copy, Default)]
pub(crate) struct ToolbarMaterial {
    pub(crate) strength: Option<f32>,
    pub(crate) opaque: bool,
}

impl ToolbarMaterial {
    fn over(self, group: Self) -> Self {
        Self {
            strength: self.strength.or(group.strength),
            opaque: self.opaque || group.opaque,
        }
    }

    pub(crate) fn strength(self) -> f32 {
        self.strength
            .unwrap_or(crate::GlassMaterial::Regular.strength())
    }

    /// The field, grouped commands and overflow chevron all use window ink.
    /// Keep the neutral solid face when any of them replaces another.
    pub(crate) fn face(self, diameter: gpui::Pixels) -> crate::GlassSurface {
        crate::GlassSurface::at_strength(self.strength(), diameter * 0.5).opaque(self.opaque)
    }
}

/// Keeps the trailing items together as a resizable window changes width.
/// Use a [`crate::GlassToolbarGroup`] for circular actions that share one glass surface.
/// System titlebar buttons and toolbar overflow are managed separately.
#[derive(IntoElement)]
pub struct GlassToolbar {
    id: ElementId,
    leading: AnyElement,
    direction: GlassLayoutDirection,
    items: Vec<AnyElement>,
    defaults: Vec<DefaultSlot>,
    material: ToolbarMaterial,
}

impl GlassToolbar {
    pub fn new(id: impl Into<ElementId>, leading: impl IntoElement) -> Self {
        Self {
            id: id.into(),
            leading: leading.into_any_element(),
            direction: GlassLayoutDirection::default(),
            items: Vec::new(),
            defaults: Vec::new(),
            material: ToolbarMaterial::default(),
        }
    }

    /// Place the leading view and trailing actions in reading order.
    pub fn layout_direction(mut self, direction: GlassLayoutDirection) -> Self {
        self.direction = direction;
        self
    }

    pub fn item(mut self, item: impl IntoElement) -> Self {
        self.items.push(item.into_any_element());
        self
    }
}

impl RenderOnce for GlassToolbar {
    fn render(self, _: &mut Window, _: &mut App) -> impl IntoElement {
        let rtl = self.direction.is_rtl();
        let (left, right) = self.direction.edges(px(12.), px(4.));
        let bar = div()
            .id(self.id)
            .w_full()
            .h(px(52.))
            .flex_none()
            .flex()
            .when(rtl, |bar| bar.flex_row_reverse())
            .pl(left)
            .pr(right)
            .gap(px(12.))
            .items_center();
        #[cfg(gpui_accesskit)]
        let bar = bar.role(gpui::Role::Toolbar);
        let items = div()
            .relative()
            .flex_none()
            .flex()
            .items_center()
            .when(rtl, |items| items.flex_row_reverse())
            .gap(px(8.));
        // Stream slots into their destination. Both edges retain declaration
        // order without allocating two temporary vectors on every frame.
        let mut bar = bar;
        #[cfg(target_os = "macos")]
        let items = if !self.items.is_empty()
            || self
                .defaults
                .iter()
                .any(|slot| slot.placement == GlassToolbarPlacement::Trailing)
        {
            items.child(titlebar::area())
        } else {
            items
        };
        let mut items = items.children(self.items);
        for slot in self.defaults {
            match slot.placement {
                GlassToolbarPlacement::Leading => bar = bar.child(slot.render(self.material)),
                GlassToolbarPlacement::Trailing => items = items.child(slot.render(self.material)),
            }
        }
        bar.child(
            div()
                .flex_1()
                .min_w_0()
                .when(rtl, |el| el.text_right())
                .overflow_hidden()
                .child(self.leading),
        )
        .child(items)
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn toolbar_overrides_strength_without_clearing_local_opacity() {
        let group = ToolbarMaterial {
            strength: Some(0.25),
            opaque: true,
        };
        let bar = ToolbarMaterial {
            strength: Some(0.75),
            opaque: false,
        };
        let inherited = ToolbarMaterial::default().over(group).face(px(36.));
        assert_eq!(inherited.strength, 0.25);
        let inline = bar.over(group).face(px(36.));
        assert_eq!(inline.strength, bar.face(px(36.)).strength);
        assert!(inline.opaque);
        assert!(group.over(bar).face(px(36.)).opaque);
        assert!(!bar.face(px(36.)).opaque);
    }
}
