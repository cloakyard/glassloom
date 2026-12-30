// Optical bounds in device pixels, shared by Metal, D3D11 and wgpu.
// Texture allocation, mip alignment and draw order belong to the renderer.
pub const MAX_MIP: u32 = 4;

#[derive(Clone, Copy, PartialEq)]
pub struct Lens {
    pub bounds: [f32; 4],
    pub scale: f32,
    pub bend: f32,
    pub frost: f32,
    pub strength: f32,
    pub radius: f32,
    pub flags: u8,
    pub single: bool,
    pub standard: bool,
    pub inactive: bool,
    pub contrast: bool,
    pub shadow: bool,
}

// Shared wire layout of the portable shader, D3D11 and Metal replay.
impl From<&[f32; 28]> for Lens {
    fn from(p: &[f32; 28]) -> Self {
        Self {
            bounds: [p[0] - p[2], p[1] - p[3], 2. * p[2], 2. * p[3]],
            scale: p[5],
            bend: p[6],
            frost: p[7],
            strength: p[8],
            radius: p[4],
            flags: p[19] as u8,
            // p[16] carries dispersion for a single lens and a diameter for a trio.
            single: p[15] == 1. && p[13] == 0.,
            standard: p[15] == 0.,
            inactive: p[10] != 0.,
            contrast: p[11] != 0.,
            // The bottom-left radius occupies the shadow slot for uneven masks.
            shadow: p[19] < 64. && p[27] != 0.,
        }
        .with_sheet_rays(p[18], p[16])
    }
}

impl Lens {
    /// Sheet rays return before the capsule branch. Disable its radius cap
    /// and include the two outer dispersion offsets in the read envelope.
    /// These are planning values only, never the shader uniforms.
    #[inline]
    pub fn with_sheet_rays(mut self, depth: f32, dispersion: f32) -> Self {
        if self.single && depth < 0. && !self.inactive {
            self.radius = 0.;
            self.bend = self.bend.abs() + 2. * dispersion.max(0.);
        }
        self
    }

    /// Encode the shape into the four join channels unused by single
    /// surfaces in both the D3D11 and wgpu uniforms. The optical radius is
    /// constant even where large circular arcs cross a lens axis.
    pub fn apply_shape(p: &mut [f32; 28], flags: u8, [tl, tr, br, bl]: [f32; 4]) {
        p[19] = f32::from(flags);
        if flags & (64 | 128) != 0 {
            p[4] = tl.max(tr).max(br.max(bl)).min(p[2]).min(p[3]);
            p[20] = tl;
            p[25] = tr;
            p[26] = br;
            p[27] = bl;
        }
    }

    /// Upper bound for the last trilinear neighbor. Match sampleDepth in
    /// ports/web/glass.mjs and the order of branches in glass.wgsl and Metal.
    pub fn sampled_mip(&self) -> u32 {
        if !self.frost.is_finite()
            || !self.strength.is_finite()
            || !self.scale.is_finite()
            || self.scale <= 0.
            || !matches!(self.flags, 0..=3 | 32 | 64 | 128)
        {
            return MAX_MIP;
        }
        // Work in texels to keep exact powers of two on their own level.
        // Standard materials have no detail ray. Inactive glass always
        // samples a 4 pt neighborhood, including at increased contrast.
        if self.standard && self.strength == 1. {
            return 0;
        }
        let mut span = self.frost;
        if !self.standard {
            if self.inactive {
                span = span.max(4. * self.scale);
            } else if self.strength > 0. {
                // LOD 0.5 needs two levels. Increased contrast bypasses
                // the button and joined-group reflection branches.
                span = span.max(2.);
                if !self.contrast && (self.flags & 2 != 0 || (!self.single && self.strength < 1.)) {
                    // Broadest reflection is 8 pt. At subpixel scales the
                    // group filter can still request LOD 1.25.
                    span = span.max(8. * self.scale).max(4.);
                }
            } else if !self.contrast && self.flags & 2 != 0 {
                // Clear skips the filtered keyline but retains the minimum
                // face blur, even with a profile that disables frost.
                span = span.max(0.45 * self.scale);
            }
        }
        if span <= 1. {
            0
        } else if span <= 2. {
            1
        } else if span <= 4. {
            2
        } else if span <= 8. {
            3
        } else {
            MAX_MIP
        }
    }

    pub fn transposed_button(&self) -> bool {
        // A custom vertical button transposes its contrast probes. The
        // horizontal probe distance can exceed the unrotated lens bounds.
        self.flags & 3 == 3
    }

    pub fn edge(&self) -> f32 {
        // Include the exterior shadow or keyline and fractional coverage.
        (self.scale * if self.shadow { 10. } else { 1. }).ceil() + 1.
    }

    pub fn snapshot_padding(&self) -> Option<f32> {
        // Flat materials only sample the original pixel. Both planners
        // add the bilinear neighbors after accounting for edge coverage.
        if self.standard && self.flags == 0 && (self.strength == 1. || self.frost == 0.) {
            return Some(self.edge());
        }
        self.inward_padding()
    }

    pub fn inward_padding(&self) -> Option<f32> {
        let [_, _, w, h] = self.bounds;
        // In glass_fragment a Regular capsule bends inward by at most one
        // radius. Its normal has the sign of the local coordinate on each
        // axis, so no displaced center can cross the opposite edge. Exclude
        // reflections, joins, custom centers and uncapped activation states.
        let inward = self.single
            && !self.inactive
            && !self.contrast
            && self.flags == 0
            && self.strength == 0.5
            && self.bend > 0.
            // The portable shader compares the supplied radius exactly.
            // Oversized radii can still enter the uncapped branch.
            && self.radius == 0.5 * w.min(h);
        inward.then(|| self.edge() + self.frost.max(4. * self.scale))
    }
}

pub fn general_padding(scale: f32, bend: f32, frost: f32, outset: f32) -> f32 {
    // Minifying rays can pass half a pixel beyond a 1 px half-size.
    let reach = if bend < 0. { -1.5 * bend } else { bend };
    // Groups use 1.5 times the frost. Button contrast reaches 4 pt.
    (1. + reach + (1.5 * frost).max(4. * scale)).max(outset)
}
