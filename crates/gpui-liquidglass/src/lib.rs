//! Liquid Glass surfaces for content painted in a GPUI window.
//! Add the surface to a sized, relative container before its foreground children.

mod button;
#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
mod button_access;
mod pair_motion;
pub use pair_motion::GlassPairMotion;
mod picker;
#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
mod picker_access;
pub use picker::GlassSegmentedPicker;
mod slider;
pub use button::GlassButton;
pub use gpui;
use gpui::{Bounds, Canvas, IntoElement, Pixels, Styled, Window, canvas, fill, px, rgb};
pub use slider::GlassSliderThumb;

/// Named positions on the glass strength scale.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassMaterial {
    Clear,
    Regular,
    /// Project preset calibrated against thick SwiftUI material over regular glass.
    Frosted,
}

impl GlassMaterial {
    pub const fn strength(self) -> f32 {
        match self {
            Self::Clear => 0.,
            Self::Regular => 0.5,
            Self::Frosted => 1.,
        }
    }
}

/// A decorative background. Input and accessibility belong to its host control.
#[derive(Clone, Copy, Debug)]
pub struct GlassSurface {
    strength: f32,
    radius: Pixels,
    opaque: bool,
    refracts: bool,
    members: u8,
    gap: Pixels,
    spacing: Pixels,
}

impl GlassSurface {
    pub fn new(material: GlassMaterial, radius: Pixels) -> Self {
        Self::at_strength(material.strength(), radius)
    }

    /// Set an app-controlled strength from 0 (Clear) through 0.5 (Regular) to 1 (Frosted).
    /// Out-of-range values clamp to the endpoints. NaN selects Regular.
    pub fn at_strength(value: f32, radius: Pixels) -> Self {
        let strength = if value.is_nan() {
            0.5
        } else {
            value.clamp(0., 1.)
        };
        Self {
            strength,
            radius,
            opaque: false,
            refracts: true,
            members: 1,
            gap: Pixels::ZERO,
            spacing: Pixels::ZERO,
        }
    }

    /// Select a solid background matching the window appearance, for example for reduced transparency.
    pub fn opaque(mut self, enabled: bool) -> Self {
        self.opaque = enabled;
        self
    }

    /// Fill a horizontal pair of equal members inside the host bounds, sampling the backdrop once.
    /// `gap` is the edge-to-edge layout distance (negative values overlap). `spacing` is the
    /// blending range. The host positions its two controls independently over this background.
    pub fn horizontal_pair(self, gap: Pixels, spacing: Pixels) -> Self {
        self.horizontal_group(2, gap, spacing)
    }

    /// Share one backdrop across a row of equal members with a uniform edge gap.
    /// Zero members paint nothing. One member fills the entire host.
    pub fn horizontal_group(mut self, members: u8, gap: Pixels, spacing: Pixels) -> Self {
        let finite = |value: Pixels| {
            if f32::from(value).is_finite() {
                value
            } else {
                Pixels::ZERO
            }
        };
        self.members = members;
        self.gap = finite(gap);
        self.spacing = finite(spacing).max(Pixels::ZERO);
        self
    }

    /// Toggle edge displacement in active windows. Inactive glass uses an unbent backdrop.
    pub fn refraction(mut self, enabled: bool) -> Self {
        self.refracts = enabled;
        self
    }

    /// Draw at the current paint position, sampling the scene painted so far.
    pub fn paint(self, bounds: Bounds<Pixels>, window: &mut Window) {
        self.paint_with_brightness(bounds, 0., window);
    }

    pub(crate) fn paint_with_brightness(
        self,
        bounds: Bounds<Pixels>,
        brightness: f32,
        window: &mut Window,
    ) {
        let width = bounds.size.width;
        if width <= Pixels::ZERO || bounds.size.height <= Pixels::ZERO {
            return;
        }
        let count = f32::from(self.members);
        let member_width = match self.members {
            0 => return,
            1 => width,
            _ => (width - self.gap.max(-width) * (count - 1.)) / count,
        };
        let offset = (width - member_width) * 0.5;
        let short_side = member_width.min(bounds.size.height);
        if short_side <= Pixels::ZERO {
            return;
        }
        let radius = self.radius.clamp(Pixels::ZERO, short_side * 0.5);
        let active = window.is_window_active();
        let [clear_frost, regular_frost, frosted_frost] = if active {
            [0.45, 8., 30.]
        } else {
            [18., 12., 32.]
        };
        let frost = if self.strength <= 0.5 {
            clear_frost + (regular_frost - clear_frost) * (self.strength * 2.)
        } else {
            regular_frost + (frosted_frost - regular_frost) * (self.strength * 2. - 1.)
        };
        let bend = if self.refracts && active { 45. } else { 0. };
        if self.opaque
            || !window.try_paint_glass_group(
                bounds,
                radius,
                px(frost),
                px(bend),
                self.strength,
                brightness,
                offset,
                self.spacing,
                self.members,
            )
        {
            let dark = matches!(
                window.appearance(),
                gpui::WindowAppearance::Dark | gpui::WindowAppearance::VibrantDark
            );
            let solid = if dark { 0x303034 } else { 0xe5e9eb };
            let mut color = rgb(solid);
            for channel in [&mut color.r, &mut color.g, &mut color.b] {
                *channel = (*channel + brightness).clamp(0., 1.);
            }
            let mut member = bounds;
            member.size.width = member_width;
            window.paint_quad(fill(member, color).corner_radii(radius));
            let pitch = (offset * 2.) / (count - 1.).max(1.);
            for i in 1..self.members {
                member.origin.x = bounds.origin.x + pitch * f32::from(i);
                window.paint_quad(fill(member, color).corner_radii(radius));
            }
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn strength_preserves_presets_and_bounds_untrusted_preferences() {
        for (preset, value) in [
            (GlassMaterial::Clear, 0.0),
            (GlassMaterial::Regular, 0.5),
            (GlassMaterial::Frosted, 1.0),
        ] {
            assert_eq!(GlassSurface::new(preset, px(38.)).strength, value);
        }
        for (input, expected) in [
            (-0.2, 0.),
            (0.37, 0.37),
            (1.4, 1.),
            (f32::NEG_INFINITY, 0.),
            (f32::INFINITY, 1.),
            (f32::NAN, 0.5),
        ] {
            assert_eq!(GlassSurface::at_strength(input, px(38.)).strength, expected);
        }
    }
}
