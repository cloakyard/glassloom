//! Layout containers use ordinary GPUI children. Only an explicit surface draws glass.
use gpui::{
    AlignSelf, AnyElement, App, Axis, Div, Pixels, StyleRefinement, Window, WindowAppearance, div,
    prelude::*, px, rgba,
};

/// A horizontal or vertical group with centered children and 8 pt spacing.
/// Use GPUI's `.gap()`, `.items_start()` or `.items_end()` to adjust it.
/// Use `.flex_row_reverse()` on a horizontal stack for right-to-left layout.
pub struct GlassStack {
    axis: Axis,
    inner: Div,
}

impl GlassStack {
    pub fn horizontal() -> Self {
        Self {
            axis: Axis::Horizontal,
            inner: div()
                .flex()
                .flex_row()
                .items_center()
                .justify_center()
                .gap(px(8.)),
        }
    }

    pub fn vertical() -> Self {
        Self {
            axis: Axis::Vertical,
            inner: div()
                .flex()
                .flex_col()
                .items_center()
                .justify_center()
                .gap(px(8.)),
        }
    }

    /// Share the available main-axis space with other spacers, respecting the minimum.
    /// Set a finite width on a row or height on a column for the spacers to fill.
    pub fn spacer(self, minimum: Pixels) -> Self {
        let minimum = if f32::from(minimum).is_finite() {
            minimum.max(px(0.))
        } else {
            px(0.)
        };
        let spacer = div().flex_1();
        let child = match self.axis {
            Axis::Horizontal => spacer.min_w(minimum),
            Axis::Vertical => spacer.min_h(minimum),
        };
        self.child(child)
    }

    /// Insert a one-point separator across the stack, adapting to the window appearance.
    pub fn divider(self) -> Self {
        let axis = self.axis;
        self.child(Separator(axis))
    }
}

impl Styled for GlassStack {
    fn style(&mut self) -> &mut StyleRefinement {
        self.inner.style()
    }
}

impl ParentElement for GlassStack {
    fn extend(&mut self, children: impl IntoIterator<Item = AnyElement>) {
        self.inner.extend(children);
    }
}

impl IntoElement for GlassStack {
    type Element = Div;
    fn into_element(self) -> Div {
        self.inner
    }
}

#[derive(IntoElement)]
struct Separator(Axis);

impl RenderOnce for Separator {
    fn render(self, window: &mut Window, _: &mut App) -> impl IntoElement {
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let mut rule = div()
            .flex_none()
            .bg(rgba(if dark { 0xffffff19 } else { 0x00000019 }));
        rule.style().align_self = Some(AlignSelf::Stretch);
        match self.0 {
            Axis::Horizontal => rule.w(px(1.)),
            Axis::Vertical => rule.h(px(1.)),
        }
    }
}

/// Overlay centered children in insertion order. Each child gets the same grid cell.
/// Size the container explicitly when using a full-bleed `GlassSurface`.
/// Use `.overflow_hidden()` to clip larger children to the container.
pub struct GlassLayers(Div);

impl GlassLayers {
    pub fn new() -> Self {
        Self(div().grid().grid_cols(1).grid_rows(1))
    }
}

impl Default for GlassLayers {
    fn default() -> Self {
        Self::new()
    }
}

impl Styled for GlassLayers {
    fn style(&mut self) -> &mut StyleRefinement {
        self.0.style()
    }
}

impl ParentElement for GlassLayers {
    fn extend(&mut self, children: impl IntoIterator<Item = AnyElement>) {
        self.0.extend(children.into_iter().map(|child| {
            div()
                .row_start(1)
                .col_start(1)
                .min_w_0()
                .min_h_0()
                .relative()
                .flex()
                .items_center()
                .justify_center()
                .child(child)
                .into_any_element()
        }));
    }
}

impl IntoElement for GlassLayers {
    type Element = Div;
    fn into_element(self) -> Div {
        self.0
    }
}
