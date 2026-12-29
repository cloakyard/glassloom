//! Pinned content lives outside the scrolled subtree. Its insets travel with
//! the rows, and its backdrop reads the final scroll position at paint time.
use super::dimension;
use crate::{
    GlassCalibration, GlassColor, GlassLayoutDirection, GlassMaterialSurface,
    GlassMaterialThickness, GlassSurface,
};
use gpui::{
    Along, AnyElement, Axis, Bounds, Pixels, ScrollHandle, canvas, div, fill, linear_color_stop,
    linear_gradient, prelude::*, px,
};

/// Appearance where content scrolls behind a pinned bar.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum GlassScrollEdgeStyle {
    /// A continuous fade toward the outside of the viewport.
    #[default]
    Soft,
    /// A bounded, non-refracting glass surface.
    Hard,
    /// A standard material at the chosen thickness, with a solid fallback.
    Material(GlassMaterialThickness),
    /// Leave the backdrop untouched. The bar and its inset stay in place.
    Hidden,
}

/// Pin arbitrary controls to the start or end of a [crate::GlassScrollView].
/// The extent is the height for vertical scrolling and width for horizontal
/// scrolling. The bar stretches across the other axis.
pub struct GlassSafeAreaBar {
    extent: f32,
    content: AnyElement,
    style: GlassScrollEdgeStyle,
    strength: f32,
    opaque: bool,
}

impl GlassSafeAreaBar {
    pub fn new(extent: Pixels, content: impl IntoElement) -> Self {
        Self {
            extent: dimension(extent, 0.),
            content: content.into_any_element(),
            style: GlassScrollEdgeStyle::Soft,
            strength: 0.5,
            opaque: false,
        }
    }

    pub fn edge_style(mut self, style: GlassScrollEdgeStyle) -> Self {
        self.style = style;
        self
    }

    /// Set the density of the fade or the strength of the hard glass.
    pub fn strength(mut self, strength: f32) -> Self {
        self.strength = GlassSurface::at_strength(strength, px(0.)).strength;
        self
    }

    /// Use a solid treatment whenever the edge effect is visible.
    pub fn opaque(mut self, opaque: bool) -> Self {
        self.opaque = opaque;
        self
    }

    fn element(self, axis: Axis, start: bool, handle: ScrollHandle) -> impl IntoElement {
        let Self {
            extent,
            content,
            style,
            strength,
            opaque,
        } = self;
        let backing = canvas(
            |_, _, _| (),
            move |bounds: Bounds<Pixels>, _, window, cx| {
                let offset = -handle.offset().along(axis);
                let depth = if start {
                    offset
                } else {
                    handle.max_offset().along(axis) - offset
                };
                if depth <= px(0.) || style == GlassScrollEdgeStyle::Hidden {
                    return;
                }
                if let GlassScrollEdgeStyle::Material(thickness) = style {
                    GlassMaterialSurface::new(thickness, px(0.))
                        .opaque(opaque)
                        .paint(bounds, window, cx);
                    return;
                }
                // Under Reduce Transparency SwiftUI removes the edge effect
                // and keeps the controls solid. An explicit opaque background
                // remains an app choice, independent of the system preference.
                if !opaque && crate::reduced_transparency(window) {
                    return;
                }
                if style == GlassScrollEdgeStyle::Hard || opaque {
                    GlassSurface::at_strength(strength, px(0.))
                        .opaque(opaque)
                        .refraction(false)
                        .paint_with_calibration(
                            bounds,
                            window,
                            GlassCalibration::for_window(window, cx),
                        );
                    return;
                }
                let angle = match (axis, start) {
                    (Axis::Vertical, true) => 180.,
                    (Axis::Vertical, false) => 0.,
                    (Axis::Horizontal, true) => 90.,
                    (Axis::Horizontal, false) => 270.,
                };
                let tint: gpui::Hsla = GlassColor::adaptive(0xffffff, 0x1e1e1e)
                    .resolve(window)
                    .into();
                let density = (f32::from(depth) / extent).min(1.) * (0.64 + 0.36 * strength);
                let gradient = linear_gradient(
                    angle,
                    linear_color_stop(tint.opacity(density), 0.),
                    linear_color_stop(tint.opacity(0.), 1.),
                );
                window.paint_quad(fill(bounds, gradient));
            },
        )
        .absolute()
        .size_full();

        let bar = div()
            .absolute()
            .overflow_hidden()
            .block_mouse_except_scroll()
            .child(backing)
            .child(content);
        let extent = px(extent);
        match (axis, start) {
            (Axis::Vertical, true) => bar.top_0().left_0().h(extent).w_full(),
            (Axis::Vertical, false) => bar.bottom_0().left_0().h(extent).w_full(),
            (Axis::Horizontal, true) => bar.left_0().top_0().w(extent).h_full(),
            (Axis::Horizontal, false) => bar.right_0().top_0().w(extent).h_full(),
        }
    }
}

#[derive(Default)]
pub(super) struct Bars {
    pub direction: GlassLayoutDirection,
    pub start: Option<GlassSafeAreaBar>,
    pub end: Option<GlassSafeAreaBar>,
}

impl Bars {
    pub fn insets(&self, length: f32) -> (f32, f32) {
        let start = self.start.as_ref().map_or(0., |b| b.extent).min(length);
        let end = self
            .end
            .as_ref()
            .map_or(0., |b| b.extent)
            .min(length - start);
        (start, end)
    }

    pub fn wrap(
        self,
        viewport: impl IntoElement,
        axis: Axis,
        width: Pixels,
        height: Pixels,
        handle: &ScrollHandle,
    ) -> AnyElement {
        if self.start.is_none() && self.end.is_none() {
            return viewport.into_any_element();
        }
        let (start, end) = self.insets(if axis == Axis::Vertical {
            height.into()
        } else {
            width.into()
        });
        let mut container = div()
            .relative()
            .overflow_hidden()
            .w(width)
            .h(height)
            .flex_none()
            .child(viewport);
        let mirrored = axis == Axis::Horizontal && self.direction.is_rtl();
        for (bar, extent, first) in [(self.start, start, true), (self.end, end, false)] {
            if let Some(mut bar) = bar
                && extent > 0.
            {
                bar.extent = extent;
                container = container.child(bar.element(axis, first != mirrored, handle.clone()));
            }
        }
        container.into_any_element()
    }
}
