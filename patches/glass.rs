// Installed in both pinned GPUI trees by the prepare scripts.
use crate::{Bounds, Pixels};

impl crate::Window {
    /// Paint one ellipse (None) or a lens with four clockwise corner radii
    /// starting at the top left. Negative spacing selects continuous corners.
    pub fn try_paint_shaped_glass_surface_in(
        &mut self,
        bounds: Bounds<Pixels>,
        mut lens: GlassLens,
        dark: bool,
        radii: Option<[Pixels; 4]>,
    ) -> bool {
        if lens.members != 1 || lens.center_offset != Pixels::ZERO || lens.vertical || lens.button {
            return false;
        }
        let Some(mask) = GlassMask::resolve(
            bounds.size.width.into(),
            bounds.size.height.into(),
            lens.spacing < Pixels::ZERO,
            radii.map(|r| r.map(f32::from)),
        ) else {
            return false;
        };
        if radii.is_none() {
            lens.spacing = Pixels::ZERO;
        }
        lens.radius = crate::px(mask.radius);
        self.paint_masked_glass(bounds, lens, dark, mask)
    }

    /// Fade a glass paint and its solid fallback together. The caller's
    /// inherited opacity still applies and is restored for the next paint.
    pub fn with_glass_opacity<R>(&mut self, amount: f32, paint: impl FnOnce(&mut Self) -> R) -> R {
        if amount >= 1. {
            paint(self)
        } else {
            self.with_element_opacity(Some(amount.max(0.)), paint)
        }
    }
}

// Keep mask resolution independent of the platform and of the device scale.
// Shape bits match the layout_flags in glass.wgsl. In particular, a rounded
// lens that reaches the middle of one edge is not necessarily a capsule.
#[derive(Clone, Copy, Default)]
pub(crate) struct GlassMask {
    pub flags: u8,
    pub radii: [f32; 4],
    radius: f32,
}

impl GlassMask {
    fn resolve(width: f32, height: f32, continuous: bool, radii: Option<[f32; 4]>) -> Option<Self> {
        if !width.is_finite() || !height.is_finite() || width <= 0. || height <= 0. {
            return None;
        }
        let half = 0.5 * width.min(height);
        let Some([tl, tr, br, bl]) = radii else {
            return Some(Self {
                flags: 32,
                radius: half,
                radii: [half; 4],
            });
        };
        let corners = [tl, tr, br, bl];
        if !corners.iter().all(|r| r.is_finite() && *r >= 0.) {
            return None;
        }
        let largest = tl.max(tr).max(br.max(bl));
        // As in SwiftUI and the Web mask, non-overlapping circular arcs
        // may cross an axis. Clamp colliding radii separately.
        let wide = !continuous
            && largest > half
            && tl + tr <= width
            && bl + br <= width
            && tl + bl <= height
            && tr + br <= height;
        Some(Self {
            flags: if wide { 128 } else { 64 },
            radius: largest.min(half),
            radii: if wide {
                corners
            } else {
                corners.map(|r| r.min(half))
            },
        })
    }
}

/// A single paint request, in logical points. The window supplies device scale,
/// appearance, activation, opacity and clipping when it records the primitive.
#[derive(Clone, Copy, Debug)]
#[allow(missing_docs)]
pub struct GlassLens {
    pub radius: Pixels,
    pub frost: Pixels,
    pub bend: Pixels,
    pub strength: f32,
    pub brightness: f32,
    pub center_offset: Pixels,
    pub spacing: Pixels,
    pub members: u8,
    pub vertical: bool,
    /// Group diameters, or [dispersion, directional thumb rim width,
    /// return depth] for one lens. Positive depth turns the switch ray
    /// back to the rail. Negative depth belongs to the pull sheet.
    pub diameters: [f32; 3],
    pub button: bool,
    pub finish: GlassFinish,
    pub group_edge: GlassGroupEdge,
}

impl GlassLens {
    /// A flat, diffused background with no refracting members. Zero members
    /// selects this branch in the existing quad layout on all three backends.
    /// Strength is the tint opacity and brightness is the neutral tint level.
    pub fn standard_material(
        radius: Pixels,
        blur: Pixels,
        tint: f32,
        opacity: f32,
        saturation: f32,
    ) -> Self {
        Self {
            radius,
            frost: blur,
            bend: Pixels::ZERO,
            strength: opacity,
            brightness: tint,
            center_offset: Pixels::ZERO,
            spacing: Pixels::ZERO,
            members: 0,
            vertical: false,
            diameters: [0.; 3],
            button: false,
            finish: GlassFinish {
                saturation,
                ..GlassFinish::default()
            },
            group_edge: GlassGroupEdge::default(),
        }
    }
}

/// Dimensionless multipliers for the calibrated material. Metal reads this
/// structure directly from the quad. Each channel is neutral at one.
#[derive(Clone, Copy, Debug, PartialEq)]
#[repr(C)]
pub struct GlassFinish {
    /// Scale of the reflection's inward falloff, independent of coverage.
    pub rim_width: f32,
    /// Directional reflection intensity.
    pub highlight: f32,
    /// Broad reflected glow intensity.
    pub halo: f32,
    /// Chroma relative to the rendered face's luminance.
    pub saturation: f32,
}

impl Default for GlassFinish {
    fn default() -> Self {
        Self {
            rim_width: 1.,
            highlight: 1.,
            halo: 1.,
            saturation: 1.,
        }
    }
}

/// Independent group effects. Each byte covers the unit interval.
/// Zero preserves the original sample. One selects the calibrated treatment.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
#[repr(C)]
pub struct GlassGroupEdge {
    /// Normalized change to the ray's falloff.
    pub falloff: u8,
    /// Normalized contribution of the broader detail sample.
    pub filtering: u8,
    /// Amount of the soft shadow below a group, independent of refraction.
    pub shadow: u8,
    /// Spread of the reflected color and the refracted edge footprint.
    pub diffusion: u8,
}

impl GlassGroupEdge {
    /// Quantize profile values once, before recording on any backend.
    pub fn new(falloff: f32, filtering: f32) -> Self {
        let pack = |v: f32| (v.clamp(0., 1.) * 255.).round() as u8;
        Self {
            falloff: pack(falloff),
            filtering: pack(filtering),
            ..Self::default()
        }
    }

    /// Diffuse only the edge of a refracting group. This does not change
    /// the width of its silhouette or the blur of the interior.
    pub fn with_diffusion(mut self, amount: f32) -> Self {
        self.diffusion = (amount.clamp(0., 1.) * 255.).round() as u8;
        self
    }

    /// Set the shadow blend without changing the refraction settings.
    pub fn with_shadow(mut self, amount: f32) -> Self {
        self.shadow = (amount.clamp(0., 1.) * 255.).round() as u8;
        self
    }

    /// Return the shadow blend in the shader's unit interval.
    pub fn shadow_strength(self) -> f32 {
        f32::from(self.shadow) / 255.
    }

    /// Extra device pixels needed to paint the soft shadow. Keep the
    /// support in sync with the distance cutoff in the fragment shaders.
    pub fn shadow_outset(self, scale: f32) -> f32 {
        if self.shadow == 0 {
            0.
        } else {
            (10. * scale).ceil()
        }
    }

    /// The two refraction controls in the range 0 through 1.
    pub fn normalized(self) -> [f32; 2] {
        [self.falloff, self.filtering].map(|v| f32::from(v) / 255.)
    }
}
