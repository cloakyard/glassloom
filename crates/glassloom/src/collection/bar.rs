//! Pinned content lives outside the scrolled subtree. Its insets travel with
//! the rows, and its backdrop reads the final scroll position at paint time.
use super::dimension;
use crate::{
    GlassCalibration, GlassColor, GlassControlPresentation, GlassLayoutDirection,
    GlassMaterialSurface, GlassMaterialThickness, GlassParameter, GlassProfiles, GlassSurface,
};
use gpui::{
    Along, AnyElement, Axis, Bounds, GlassLens, Pixels, ScrollHandle, canvas, div, fill,
    linear_color_stop, linear_gradient, prelude::*, px, rgb,
};

/// Appearance where content scrolls behind a pinned bar.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum GlassScrollEdgeStyle {
    /// A stationary vertical fade extending up to 10 pt beyond the pinned bar
    /// on desktop and 36 pt in the touch presentation.
    /// Horizontal bars keep the underlying row visible.
    #[default]
    Soft,
    /// A bounded vertical blur with a one-device-pixel separator.
    /// Horizontal bars keep the underlying row visible.
    Hard,
    /// A standard material at the chosen thickness, with a solid fallback.
    Material(GlassMaterialThickness),
    /// Leave the backdrop untouched. The bar and its inset stay in place.
    Hidden,
}

// The touch profile follows the iPhone and iPad safe-area recordings.
fn edge_appearance(
    mode: GlassControlPresentation,
    hard: bool,
    dark: bool,
    strength: f32,
) -> (GlassColor, f32, f32) {
    let density = 0.7 + 0.3 * strength;
    if mode == GlassControlPresentation::Desktop {
        return (GlassColor::adaptive(0xffffff, 0x1e1e1e), density, 10.);
    }
    let (color, alpha) = if hard {
        (
            GlassColor::adaptive(0xe0e0e0, 0x191919),
            if dark { 0.73 } else { 0.67 },
        )
    } else {
        (
            GlassColor::adaptive(0xd3d3d3, 0x1e1e1e),
            if dark { 0.9 } else { 0.75 },
        )
    };
    (color, (density * (alpha / 0.85)).min(1.), 36.)
}

/// Pin arbitrary controls to the start or end of a [crate::GlassScrollView].
/// The extent is the height for vertical scrolling and width for horizontal
/// scrolling. The bar stretches across the other axis.
pub struct GlassSafeAreaBar {
    extent: f32,
    content: AnyElement,
    style: GlassScrollEdgeStyle,
    presentation: Option<GlassControlPresentation>,
    strength: f32,
    opaque: bool,
}

impl GlassSafeAreaBar {
    pub fn new(extent: Pixels, content: impl IntoElement) -> Self {
        Self {
            extent: dimension(extent, 0.),
            content: content.into_any_element(),
            style: GlassScrollEdgeStyle::Soft,
            presentation: None,
            strength: 0.5,
            opaque: false,
        }
    }

    pub fn edge_style(mut self, style: GlassScrollEdgeStyle) -> Self {
        self.style = style;
        self
    }

    /// Override the application presentation for this edge only. Touch uses
    /// a longer soft fade and a lighter veil over hard edges. The bar bounds,
    /// pinned controls and scroll insets stay fixed.
    pub fn presentation(mut self, presentation: GlassControlPresentation) -> Self {
        self.presentation = Some(presentation);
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

    fn element(
        self,
        axis: Axis,
        start: bool,
        handle: ScrollHandle,
        room: Pixels,
    ) -> impl IntoElement {
        let Self {
            extent,
            content,
            style,
            presentation,
            strength,
            opaque,
        } = self;
        let backing = canvas(
            |_, _, _| (),
            move |mut bounds: Bounds<Pixels>, _, window, cx| {
                let offset = -handle.offset().along(axis);
                let depth = if start {
                    offset
                } else {
                    handle.max_offset().along(axis) - offset
                };
                let hard = style == GlassScrollEdgeStyle::Hard && !opaque;
                if style == GlassScrollEdgeStyle::Hidden || (depth <= px(0.) && !hard) {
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
                if !opaque && (axis == Axis::Horizontal || crate::reduced_transparency(window)) {
                    return;
                }
                if opaque {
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
                // Keep this profile in step with scrollEdgeLayer's safeArea path.
                // The rows move into a fixed veil. Scaling its alpha by the
                // scroll distance would fade the first row a second time.
                let mode = presentation.unwrap_or_else(|| GlassControlPresentation::current(cx));
                let dark = GlassProfiles::dark(window.appearance());
                let (color, density, reach) = edge_appearance(mode, hard, dark, strength);
                let tint: gpui::Hsla = color.resolve(window).into();
                if hard {
                    use GlassParameter::*;
                    let profile = GlassCalibration::for_window(window, cx);
                    let lens = GlassLens::standard_material(
                        px(0.),
                        px(10. * profile.value(MaterialBlurScale)),
                        (tint.l + profile.value(MaterialBrightness) / 255.).clamp(0., 1.),
                        (density * profile.value(MaterialTintScale)).min(1.),
                        profile.value(MaterialSaturation),
                    );
                    if depth > px(0.) && !window.try_paint_glass_surface(bounds, lens) {
                        window.paint_quad(fill(bounds, tint.opacity(density)));
                    }
                    // The separator stays visible at rest. It belongs to
                    // the viewport, immediately outside the blurred strip.
                    let scale = window.scale_factor();
                    let line = px(1. / scale);
                    if room >= line {
                        let edge = if start { bounds.bottom() } else { bounds.top() };
                        bounds.origin.y =
                            (edge * scale).round() / scale - if start { px(0.) } else { line };
                        bounds.size.height = line;
                        let rule: gpui::Hsla = rgb(if dark { 0xffffff } else { 0 }).into();
                        window.paint_quad(fill(
                            bounds,
                            rule.opacity(if dark { 18. / 255. } else { 26. / 255. }),
                        ));
                    }
                    return;
                }
                let extra = room.min(px(reach));
                bounds.size.height += extra;
                if !start {
                    bounds.origin.y -= extra;
                }
                let angle = if start { 180. } else { 0. };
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
            .block_mouse_except_scroll()
            .child(backing)
            // Clip the controls to the bar, leaving the backing clipped
            // by the outer viewport without expanding the hit target.
            .child(
                div()
                    .relative()
                    .size_full()
                    .overflow_hidden()
                    .child(content),
            );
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
        let room = (height - px(start + end)).max(px(0.));
        let room = if start > 0. && end > 0. {
            room * 0.5
        } else {
            room
        };
        for (bar, extent, first) in [(self.start, start, true), (self.end, end, false)] {
            if let Some(mut bar) = bar
                && extent > 0.
            {
                bar.extent = extent;
                container =
                    container.child(bar.element(axis, first != mirrored, handle.clone(), room));
            }
        }
        container.into_any_element()
    }
}
