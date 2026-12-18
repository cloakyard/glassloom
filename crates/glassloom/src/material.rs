//! Flat background materials. Share the renderer's ordered backdrop and
//! calibration infrastructure, keeping the five thicknesses independent of
//! the Clear, Regular and Frosted Liquid Glass strength scale.
use crate::{GlassCalibration, GlassParameter::*, GlassProfiles, reduced_transparency};
use gpui::{
    App, Bounds, Canvas, GlassLens, IntoElement, Pixels, Rgba, Styled, Window, WindowAppearance,
    canvas, fill, px, rgb,
};

/// Standard background materials, in order of increasing separation from the backdrop.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassMaterialThickness {
    UltraThin,
    Thin,
    Regular,
    Thick,
    UltraThick,
}

impl GlassMaterialThickness {
    pub const ALL: [Self; 5] = [
        Self::UltraThin,
        Self::Thin,
        Self::Regular,
        Self::Thick,
        Self::UltraThick,
    ];

    // SwiftUI macOS 26.7.3, Reduce Transparency. Each entry pairs the
    // neutral fill with its primary and secondary foreground swatches.
    fn solid(self, dark: bool) -> [Rgba; 3] {
        let tones = if dark {
            [
                [32, 232, 156],
                [38, 233, 162],
                [44, 233, 168],
                [50, 234, 174],
                [56, 235, 180],
            ]
        } else {
            [
                [222, 67, 95],
                [228, 69, 101],
                [234, 71, 107],
                [240, 72, 113],
                [246, 74, 119],
            ]
        };
        tones[self as usize].map(|v| rgb(v * 0x010101))
    }

    fn lens(self, dark: bool, radius: Pixels, profile: &GlassCalibration) -> GlassLens {
        // Translucent starting points. Use the same blur footprint in logical
        // pixels on every backend and keep backdrop tint separate from chroma.
        let index = self as usize;
        let blur = [6., 8., 10., 13., 16.][index] * profile.value(MaterialBlurScale);
        let opacity = if dark {
            [0.62, 0.69, 0.76, 0.83, 0.90]
        } else {
            [0.54, 0.62, 0.70, 0.78, 0.86]
        }[index];
        let tone = if dark { 24. } else { 252. };
        GlassLens::standard_material(
            radius,
            px(blur),
            ((tone + profile.value(MaterialBrightness)) / 255.).clamp(0., 1.),
            (opacity * profile.value(MaterialTintScale)).min(1.),
            profile.value(MaterialSaturation),
        )
    }
}

/// Foreground colors appropriate for a material's current appearance and opacity.
#[derive(Clone, Copy, Debug)]
pub struct GlassMaterialForeground {
    pub primary: Rgba,
    pub secondary: Rgba,
}

/// Place first in a bounded relative container. Resolve the text colors with
/// [Self::foreground] each render to follow changes in transparency or theme.
#[derive(Clone, Copy, Debug)]
pub struct GlassMaterialSurface {
    thickness: GlassMaterialThickness,
    radius: Pixels,
    appearance: Option<WindowAppearance>,
    opaque: bool,
}

impl GlassMaterialSurface {
    pub fn new(thickness: GlassMaterialThickness, radius: Pixels) -> Self {
        Self {
            thickness,
            radius: if f32::from(radius).is_finite() {
                radius.max(px(0.))
            } else {
                px(0.)
            },
            appearance: None,
            opaque: false,
        }
    }

    /// Override the appearance for this surface and its foreground only.
    /// The matching light or dark profile is selected at paint time.
    pub fn appearance(mut self, appearance: WindowAppearance) -> Self {
        self.appearance = Some(appearance);
        self
    }

    /// Explicitly request the solid treatment. False still honors macOS
    /// Reduce Transparency and the Windows build without backdrop rendering.
    pub fn opaque(mut self, opaque: bool) -> Self {
        self.opaque = opaque;
        self
    }

    fn solid(&self, window: &Window) -> bool {
        #[cfg(target_os = "windows")]
        if !cfg!(feature = "windows-glass") {
            return true;
        }
        self.opaque || reduced_transparency(window)
    }

    pub fn foreground(&self, window: &Window) -> GlassMaterialForeground {
        let dark = GlassProfiles::dark(self.appearance.unwrap_or_else(|| window.appearance()));
        if self.solid(window) {
            let [_, primary, secondary] = self.thickness.solid(dark);
            GlassMaterialForeground { primary, secondary }
        } else {
            let primary = rgb(if dark { 0xffffff } else { 0x101010 });
            GlassMaterialForeground {
                primary,
                secondary: Rgba { a: 0.76, ..primary },
            }
        }
    }

    /// Paint behind custom content from a canvas, using the installed profiles.
    pub fn paint(self, bounds: Bounds<Pixels>, window: &mut Window, cx: &App) {
        let side = bounds.size.width.min(bounds.size.height);
        if side <= px(0.) {
            return;
        }
        let radius = self.radius.min(side * 0.5);
        let appearance = self.appearance.unwrap_or_else(|| window.appearance());
        let dark = GlassProfiles::dark(appearance);
        if !self.solid(window) {
            let profile = GlassProfiles::current(cx).for_appearance(appearance);
            if window.try_paint_glass_surface(bounds, self.thickness.lens(dark, radius, profile)) {
                return;
            }
        }
        window.paint_quad(fill(bounds, self.thickness.solid(dark)[0]).corner_radii(radius));
    }
}

impl IntoElement for GlassMaterialSurface {
    type Element = Canvas<()>;

    fn into_element(self) -> Self::Element {
        canvas(
            |_, _, _| (),
            move |bounds, _, window, cx| self.paint(bounds, window, cx),
        )
        .absolute()
        .inset_0()
        .size_full()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{Environment, Lens};

    #[test]
    fn material_and_liquid_glass_profiles_are_independent_in_both_directions() {
        let base = GlassCalibration::default();
        let mut glass = base;
        glass.set(FrostScale, 0.).unwrap();
        glass.set(Saturation, 0.).unwrap();
        glass.set(Brightness, 52.).unwrap();
        let mut materials = base;
        materials.set(MaterialBlurScale, 2.).unwrap();
        materials.set(MaterialTintScale, 2.).unwrap();
        materials.set(MaterialBrightness, -64.).unwrap();
        materials.set(MaterialSaturation, 0.).unwrap();
        for dark in [true, false] {
            let env = Environment {
                active: true,
                dark,
                refracts: true,
                short_side: 80.,
            };
            let liquid = |p: &GlassCalibration| p.resolve(0.5, Lens::Surface, env);
            assert_eq!(liquid(&base), liquid(&materials));
            assert_ne!(liquid(&base), liquid(&glass));
            for t in GlassMaterialThickness::ALL {
                let inputs = |profile| {
                    let lens = t.lens(dark, px(12.), profile);
                    (
                        lens.frost,
                        lens.strength,
                        lens.brightness,
                        lens.finish.saturation,
                    )
                };
                let defaults = inputs(&base);
                assert_eq!(inputs(&glass), defaults);
                let (blur, alpha, tone, saturation) = inputs(&materials);
                assert_eq!(blur, defaults.0 * 2.);
                assert_eq!(alpha, 1.);
                assert!(tone >= 0. && tone < defaults.2);
                assert_eq!(saturation, 0.);
            }
        }
    }
}
