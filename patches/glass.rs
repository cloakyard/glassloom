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
