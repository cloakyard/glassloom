// Installed in both pinned GPUI trees by the prepare scripts.
use crate::Pixels;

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
    pub diameters: [f32; 3],
    pub button: bool,
    pub finish: GlassFinish,
    pub group_edge: GlassGroupEdge,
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

/// Independent blend amounts for a group's edge curvature and detail filter.
/// Two normalized bytes keep the Metal quad's 64-byte glass prefix intact.
/// Zero preserves the original sample. One selects the calibrated treatment.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
#[repr(C)]
pub struct GlassGroupEdge {
    /// Normalized change to the ray's falloff.
    pub falloff: u8,
    /// Normalized contribution of the broader detail sample.
    pub filtering: u8,
}

impl GlassGroupEdge {
    /// Quantize profile values once, before recording on any backend.
    pub fn new(falloff: f32, filtering: f32) -> Self {
        let pack = |v: f32| (v.clamp(0., 1.) * 255.).round() as u8;
        Self {
            falloff: pack(falloff),
            filtering: pack(filtering),
        }
    }

    /// The portable shader consumes two floats in the range 0 through 1.
    pub fn normalized(self) -> [f32; 2] {
        [self.falloff, self.filtering].map(|v| f32::from(v) / 255.)
    }
}
