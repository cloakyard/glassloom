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
        bar.child(
            div()
                .flex_1()
                .min_w_0()
                .overflow_hidden()
                .child(self.leading),
        )
        .child(
            div()
                .flex_none()
                .flex()
                .items_center()
                .gap(px(8.))
                .children(self.items),
        )
    }
}
