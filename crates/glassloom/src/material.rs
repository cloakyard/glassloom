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

    fn fallback(self, dark: bool, protect_text: bool) -> [Rgba; 3] {
        let mut palette = self.solid(dark);
        if protect_text && !dark {
            // Keep the measured face. Only the three heaviest light
            // materials need darker secondary ink in the solid palette.
            let level = [95, 101, 104, 108, 112][self as usize];
            palette[2] = rgb(level * 0x010101);
        }
        palette
    }

    // The SwiftUI chart at increased contrast uses five opaque fills and
    // retains separate secondary ink, independently of Reduce Transparency.
    fn increased(self, dark: bool) -> [Rgba; 3] {
        let index = self as usize;
        let tones = if dark {
            [10 * index, 255, 178 + 3 * index]
        } else {
            [210 + 10 * index, 0, [51, 54, 56, 58, 61][index]]
        };
        tones.map(|v| rgb(v as u32 * 0x010101))
    }

    // Translucent ink sits over a wider range of backgrounds on thinner
    // materials. Keep the two roles distinct even on the lightest dark plate.
    // Match the Web finish in ports/web/material.mjs.
    fn live_ink(self, dark: bool) -> GlassMaterialForeground {
        let index = self as usize;
        let (ink, primary, secondary) = if dark {
            (
                rgb(0xffffff),
                [0.92, 0.90, 0.90, 0.90, 0.90][index],
                [0.82, 0.79, 0.76, 0.69, 0.64][index],
            )
        } else {
            (rgb(0), 0.72, [0.70, 0.66, 0.63, 0.60, 0.58][index])
        };
        GlassMaterialForeground {
            primary: Rgba { a: primary, ..ink },
            secondary: Rgba {
                a: secondary,
                ..ink
            },
        }
    }

    fn lens(self, dark: bool, radius: Pixels, profile: &GlassCalibration) -> GlassLens {
        // Fit against SwiftUI standard faces. Use one blur footprint in logical
        // pixels on every backend and keep backdrop tint separate from chroma.
        let index = self as usize;
        let blur = [6.5, 7., 8., 11., 13.5][index] * profile.value(MaterialBlurScale);
        let opacity = if dark {
            [0.79, 0.82, 0.85, 0.89, 0.93]
        } else {
            [0.77, 0.81, 0.85, 0.89, 0.93]
        }[index];
        let tone = if dark {
            [86., 77., 69., 60., 54.]
        } else {
            [180., 193., 205., 215., 222.]
        }[index];
        // Map the profile's 1.3 default to the measured chroma boost without
        // flattening the remaining range. Zero stays monochrome and 2 stays 2.
        let chroma = profile.value(MaterialSaturation);
        let saturation = (chroma * (1.85 / 1.3)).min(2. - (2. - chroma) * (0.15 / 0.7));
        GlassLens::standard_material(
            radius,
            px(blur),
            ((tone + profile.value(MaterialBrightness)) / 255.).clamp(0., 1.),
            (opacity * profile.value(MaterialTintScale)).min(1.),
            saturation,
        )
    }

    fn protect_ink(self, dark: bool, lens: &mut GlassLens) {
        // Maximum channel distance from black (dark) or white (light)
        // at 4.5:1 for both live ink roles, including rounding. Limiting
        // each channel bounds their weighted sum even on saturated art.
        let limit = if dark {
            [99., 96., 92., 83., 75.]
        } else {
            [104., 92., 80., 62., 47.]
        }[self as usize]
            / 255.;
        // The shader saturates before tinting, then clips. Bound that
        // intermediate too. Rescale the mix once, retaining blur and chroma.
        let offset = lens.strength
            * if dark {
                lens.brightness
            } else {
                1. - lens.brightness
            };
        let span = offset + (1. - lens.strength) * lens.finish.saturation.max(1.);
        if span > limit {
            let gain = limit / span;
            lens.strength = 1. - (1. - lens.strength) * gain;
            let distance = offset * gain / lens.strength;
            lens.brightness = if dark { distance } else { 1. - distance };
        }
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
    increased: bool,
    protect_text: bool,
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
            increased: false,
            protect_text: false,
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

    /// Request the high-contrast fill and ink for this surface. False
    /// still respects a system increase-contrast request when available.
    pub fn increased_contrast(mut self, increased: bool) -> Self {
        self.increased = increased;
        self
    }

    /// Limit the live tint and backdrop contribution for small text. Use
    /// both ink roles from [Self::foreground] inside the fully covered face.
    /// Targets 4.5:1 in sRGB, excluding antialiasing and the rounded edge.
    /// Solid materials adjust secondary ink where needed. Increased
    /// contrast still takes precedence.
    pub fn protect_text(mut self, enabled: bool) -> Self {
        self.protect_text = enabled;
        self
    }

    fn solid(&self, window: &Window, dark: bool) -> Option<[Rgba; 3]> {
        if self.increased || !crate::button::standard_contrast(window) {
            Some(self.thickness.increased(dark))
        } else if !crate::can_sample_backdrop(self.opaque, reduced_transparency(window)) {
            Some(self.thickness.fallback(dark, self.protect_text))
        } else {
            None
        }
    }

    pub fn foreground(&self, window: &Window) -> GlassMaterialForeground {
        let dark = GlassProfiles::dark(self.appearance.unwrap_or_else(|| window.appearance()));
        if let Some([_, primary, secondary]) = self.solid(window, dark) {
            GlassMaterialForeground { primary, secondary }
        } else {
            self.thickness.live_ink(dark)
        }
    }

    /// Paint behind custom content from a canvas, using the installed profiles.
    pub fn paint(self, bounds: Bounds<Pixels>, window: &mut Window, cx: &App) {
        if !crate::valid_surface_bounds(bounds) {
            return;
        }
        let side = bounds.size.width.min(bounds.size.height);
        let radius = self.radius.min(side * 0.5);
        let appearance = self.appearance.unwrap_or_else(|| window.appearance());
        let dark = GlassProfiles::dark(appearance);
        let face = if let Some([face, _, _]) = self.solid(window, dark) {
            face
        } else {
            let profile = GlassProfiles::current(cx).for_appearance(appearance);
            let mut lens = self.thickness.lens(dark, radius, profile);
            if self.protect_text {
                self.thickness.protect_ink(dark, &mut lens);
            }
            if window.try_paint_glass_surface(bounds, lens) {
                return;
            }
            self.thickness.solid(dark)[0]
        };
        window.paint_quad(fill(bounds, face).corner_radii(radius));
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

    fn check_live_ink(t: GlassMaterialThickness, dark: bool, profile: &GlassCalibration) {
        let ink = t.live_ink(dark);
        // Check every quantized channel in the reachable interval. If the
        // lighter value + .05 is >= 4.5 times the darker + .05 separately
        // for R, G and B, it is also true for their weighted sum.
        let light = |v: f32| crate::calibration::luminance(rgb(v as u32 * 0x010101)) + 0.05;
        let mut lens = t.lens(dark, px(12.), profile);
        let before = (lens.frost, lens.finish.saturation);
        t.protect_ink(dark, &mut lens);
        assert_eq!(before, (lens.frost, lens.finish.saturation));
        assert!((0. ..=1.).contains(&lens.brightness));
        assert!((0. ..=1.).contains(&lens.strength));
        assert_eq!(lens.strength < 1., profile.value(MaterialTintScale) < 2.);
        let spill = (lens.finish.saturation - 1.).max(0.);
        let channel = |v: f32| {
            let value = lens.strength * lens.brightness + (1. - lens.strength) * v;
            (255. * value.clamp(0., 1.)).round() as i32
        };
        for n in channel(-spill)..=channel(1. + spill) {
            let face = n as f32;
            for role in [ink.primary, ink.secondary] {
                let text = face + (255. * role.r - face) * role.a;
                // Allow a two-level error in the 8-bit composite.
                let worst = if dark {
                    text.round() - 2.
                } else {
                    text.round() + 2.
                };
                let ratio = light(worst) / light(face);
                assert!(ratio.max(ratio.recip()) >= 4.5, "{t:?} {face} {worst}");
            }
        }
    }

    #[test]
    fn protected_solid_ink_keeps_the_original_face_and_primary() {
        let light = |color| crate::calibration::luminance(color) + 0.05;
        for dark in [false, true] {
            for t in GlassMaterialThickness::ALL {
                let [face, primary, secondary] = t.fallback(dark, true);
                assert_eq!(t.solid(dark), t.fallback(dark, false));
                assert_eq!([face, primary], t.solid(dark)[..2]);
                for ink in [primary, secondary] {
                    let ratio = light(ink) / light(face);
                    assert!(ratio.max(ratio.recip()) >= 4.5);
                }
            }
        }
    }

    #[test]
    fn protected_ink_covers_every_srgb_channel_after_profile_edits() {
        for brightness in [-64., 0., 64.] {
            for tint in [0., 0.5, 1., 2.] {
                for saturation in [0., 1.3, 2.] {
                    let mut profile = GlassCalibration::default();
                    profile.set(MaterialTintScale, tint).unwrap();
                    profile.set(MaterialSaturation, saturation).unwrap();
                    profile.set(MaterialBrightness, brightness).unwrap();
                    for t in GlassMaterialThickness::ALL {
                        check_live_ink(t, true, &profile);
                        check_live_ink(t, false, &profile);
                    }
                }
            }
        }
    }

    #[test]
    fn live_thickness_orders_blur_and_separates_ink_from_solid_profiles() {
        for dark in [false, true] {
            let mut previous_blur = px(0.);
            let mut previous_secondary = 1.;
            for thickness in GlassMaterialThickness::ALL {
                let blur = thickness
                    .lens(dark, px(12.), &GlassCalibration::default())
                    .frost;
                let ink = thickness.live_ink(dark);
                assert!(blur > previous_blur);
                assert!(ink.secondary.a > 0. && ink.secondary.a < previous_secondary);
                assert!(ink.secondary.a < ink.primary.a && ink.primary.a < 1.);
                let tone = if dark { 1. } else { 0. };
                for color in [ink.primary, ink.secondary] {
                    assert_eq!([color.r, color.g, color.b], [tone; 3]);
                }
                for palette in [thickness.solid(dark), thickness.increased(dark)] {
                    assert!(palette.iter().all(|color| color.a == 1.));
                }
                previous_blur = blur;
                previous_secondary = ink.secondary.a;
            }
        }
    }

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
