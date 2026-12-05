//! Liquid Glass surfaces for content painted in a GPUI window.
//! Add the surface to a sized, relative container before its foreground children.

pub use gpui;
use gpui::{Bounds, Canvas, IntoElement, Pixels, Styled, Window, canvas, fill, px, rgb};

/// Appearance calibrated against the matching native SwiftUI glass on macOS.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassMaterial {
    Clear,
    Regular,
}

/// A decorative background. Input and accessibility belong to its host control.
#[derive(Clone, Copy, Debug)]
pub struct GlassSurface {
    material: GlassMaterial,
    radius: Pixels,
    opaque: bool,
    refracts: bool,
}

impl GlassSurface {
    pub fn new(material: GlassMaterial, radius: Pixels) -> Self {
        Self {
            material,
            radius,
            opaque: false,
            refracts: true,
        }
    }

    /// Select the solid light background, for example for reduced transparency.
    pub fn opaque(mut self, enabled: bool) -> Self {
        self.opaque = enabled;
        self
    }

    /// Toggle edge displacement independently of frosting and color.
    pub fn refraction(mut self, enabled: bool) -> Self {
        self.refracts = enabled;
        self
    }

    /// Draw at the current paint position, sampling the scene painted so far.
    pub fn paint(self, bounds: Bounds<Pixels>, window: &mut Window) {
        let short_side = bounds.size.width.min(bounds.size.height);
        if short_side <= Pixels::ZERO {
            return;
        }
        let radius = self.radius.clamp(Pixels::ZERO, short_side * 0.5);
        let frost = match self.material {
            GlassMaterial::Regular => 8.,
            GlassMaterial::Clear if window.is_window_active() => 0.45,
            GlassMaterial::Clear => 4.5,
        };
        let bend = if self.refracts { 45. } else { 0. };
        if self.opaque
            || !window.try_paint_glass(
                bounds,
                radius,
                px(frost),
                px(bend),
                self.material == GlassMaterial::Regular,
            )
        {
            window.paint_quad(fill(bounds, rgb(0xe5e9eb)).corner_radii(radius));
        }
    }
}

impl IntoElement for GlassSurface {
    type Element = Canvas<()>;

    fn into_element(self) -> Self::Element {
        canvas(
            |_, _, _| (),
            move |bounds, _, window, _| self.paint(bounds, window),
        )
        .absolute()
        .inset_0()
        .size_full()
    }
}
