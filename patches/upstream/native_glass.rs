// Diagnostic port for the standalone GPUI Metal renderer. Share snapshots
// only within a batch and only when no lens can see another's paint.
use super::*;
use gpui::GlassBackdrop;
use objc2_metal::{MTLBlitCommandEncoder, MTLOrigin, MTLScissorRect, MTLSize};

#[allow(dead_code)]
#[path = "glass_region.rs"]
mod sampling;

// Generated from the portable renderer alongside the canonical WGSL shader.
include!("glass_params.rs");

type Texture = Retained<ProtocolObject<dyn MTLTexture>>;
type Encoder = Retained<ProtocolObject<dyn MTLRenderCommandEncoder>>;

pub(super) struct Glass {
    pipeline: Retained<ProtocolObject<dyn MTLRenderPipelineState>>,
    plan: sampling::PlanCache,
    snapshots: Vec<Texture>,
    #[cfg(test)]
    pub(super) full_copy: bool,
    #[cfg(any(test, feature = "glass-presentation-trace"))]
    pub(super) transfers: [usize; 3],
}

impl Glass {
    pub(super) fn prepare(
        slot: &mut Option<Self>,
        device: &ProtocolObject<dyn MTLDevice>,
    ) -> Result<()> {
        #[cfg(any(test, feature = "glass-presentation-trace"))]
        if let Some(glass) = slot {
            glass.transfers = [0; 3];
        }
        if slot.is_some() {
            return Ok(());
        }
        let library = device
            .newLibraryWithSource_options_error(
                &NSString::from_str(include_str!("glass.metal")),
                None,
            )
            .context("compiling Glassloom shader")?;
        let pipeline = build_pipeline_state(
            device,
            &library,
            "glass",
            "vertex_",
            "fragment_",
            MTLPixelFormat::BGRA8Unorm,
            true,
        )?;
        *slot = Some(Self {
            pipeline,
            plan: Default::default(),
            snapshots: Vec::new(),
            #[cfg(test)]
            full_copy: false,
            #[cfg(any(test, feature = "glass-presentation-trace"))]
            transfers: [0; 3],
        });
        Ok(())
    }

    pub(super) fn paint(
        &mut self,
        device: &ProtocolObject<dyn MTLDevice>,
        buffer: &ProtocolObject<dyn MTLCommandBuffer>,
        target: &ProtocolObject<dyn MTLTexture>,
        lenses: &[GlassBackdrop],
        open: impl Fn() -> Result<Encoder>,
    ) -> Result<Encoder> {
        let viewport = [target.width() as u32, target.height() as u32];
        let mut active: Option<Encoder> = None;
        for group in lenses.chunks(sampling::WINDOW) {
            let profiles = group
                .iter()
                .map(|lens| sampling::metal_profile(&material(lens)));
            let passes = self.plan.prepare(viewport, profiles);
            #[cfg(test)]
            let full;
            #[cfg(test)]
            let passes = if self.full_copy {
                // Reference path from the original probe. Keep independent snapshots
                // even for disjoint siblings and generate every available mip.
                full = (0..group.len())
                    .map(|i| sampling::Pass {
                        copy: [0, 0, viewport[0], viewport[1]],
                        blit: [0, 0, viewport[0], viewport[1]],
                        mip_levels: 1 + viewport[0].max(viewport[1]).ilog2().min(4),
                        mask: 1 << i,
                    })
                    .collect::<Vec<_>>();
                full.as_slice()
            } else {
                passes
            };
            for pass in passes {
                if let Some(encoder) = active.take() {
                    encoder.endEncoding();
                }
                let snapshot = copy(&mut self.snapshots, device, buffer, target, pass)?;
                #[cfg(any(test, feature = "glass-presentation-trace"))]
                {
                    self.transfers[0] += 1;
                    self.transfers[1] += pass.blit[2] as usize * pass.blit[3] as usize;
                    for level in 1..snapshot.mipmapLevelCount() {
                        self.transfers[2] += (snapshot.width() >> level).max(1)
                            * (snapshot.height() >> level).max(1);
                    }
                }
                let encoder = open()?;
                let origin = [pass.copy[0] as f32, pass.copy[1] as f32];
                encoder.setRenderPipelineState(&self.pipeline);
                // SAFETY: shader input 1 is the tile origin in drawable pixels.
                unsafe {
                    encoder.setFragmentTexture_atIndex(Some(snapshot), 0);
                    encoder.setFragmentBytes_length_atIndex(
                        ptr::NonNull::from(&origin).cast(),
                        mem::size_of_val(&origin),
                        1,
                    );
                }
                for index in pass.indices() {
                    draw(&encoder, &group[index], viewport, origin);
                }
                active = Some(encoder);
            }
        }
        let encoder = active.context("glass batch has no lenses")?;
        encoder.setScissorRect(MTLScissorRect {
            x: 0,
            y: 0,
            width: viewport[0] as usize,
            height: viewport[1] as usize,
        });
        Ok(encoder)
    }
}

fn copy<'a>(
    pool: &'a mut Vec<Texture>,
    device: &ProtocolObject<dyn MTLDevice>,
    buffer: &ProtocolObject<dyn MTLCommandBuffer>,
    target: &ProtocolObject<dyn MTLTexture>,
    pass: &sampling::Pass,
) -> Result<&'a ProtocolObject<dyn MTLTexture>> {
    let [x, y, width, height] = pass.copy.map(|v| v as usize);
    let levels = pass.mip_levels as usize;
    let texture = if let Some(i) = pool.iter().position(|snapshot| {
        snapshot.width() == width
            && snapshot.height() == height
            && snapshot.mipmapLevelCount() == levels
    }) {
        pool.remove(i)
    } else {
        let descriptor = MTLTextureDescriptor::new();
        descriptor.setPixelFormat(target.pixelFormat());
        descriptor.setStorageMode(MTLStorageMode::Private);
        descriptor.setUsage(MTLTextureUsage::ShaderRead);
        // SAFETY: the planner clips dimensions and mip chains to the render target.
        unsafe {
            descriptor.setWidth(width);
            descriptor.setHeight(height);
            descriptor.setMipmapLevelCount(levels);
        }
        device
            .newTextureWithDescriptor(&descriptor)
            .context("allocating glass snapshot")?
    };
    // Bound retained base pixels by one current drawable, including after resize.
    let budget = target.width() * target.height();
    let mut total = width * height + pool.iter().map(|t| t.width() * t.height()).sum::<usize>();
    while pool.len() >= 4 || total > budget {
        let old = pool.remove(0);
        total -= old.width() * old.height();
    }
    pool.push(texture);
    let snapshot = pool.last().unwrap();
    let blit = buffer
        .blitCommandEncoder()
        .context("creating glass blit encoder")?;
    let [left, top, cols, rows] = pass.blit.map(|v| v as usize);
    // SAFETY: separate BGRA8 textures. The planner includes the filter halo
    // and aligns the source to the mip grid. Preserve the full grid on odd
    // axes while transferring only texels that can reach this batch.
    debug_assert!(x <= left && y <= top && left + cols <= x + width && top + rows <= y + height);
    unsafe {
        blit.copyFromTexture_sourceSlice_sourceLevel_sourceOrigin_sourceSize_toTexture_destinationSlice_destinationLevel_destinationOrigin(
            target, 0, 0, MTLOrigin { x:left, y:top, z: 0 }, MTLSize { width:cols, height:rows, depth: 1 },
            snapshot, 0, 0, MTLOrigin { x:left-x, y:top-y, z:0 }
        );
    }
    if levels > 1 {
        blit.generateMipmapsForTexture(snapshot);
    }
    blit.endEncoding();
    Ok(snapshot)
}

fn draw(
    encoder: &ProtocolObject<dyn MTLRenderCommandEncoder>,
    lens: &GlassBackdrop,
    viewport: [u32; 2],
    origin: [f32; 2],
) {
    let paint = lens.bounds.dilate(ScaledPixels(paint_outset(lens)));
    let clip = paint.intersect(&lens.content_mask.bounds);
    let x = clip.origin.x.0.floor() as usize;
    let y = clip.origin.y.0.floor() as usize;
    let right = (clip.right().0.ceil() as usize).min(viewport[0] as usize);
    let bottom = (clip.bottom().0.ceil() as usize).min(viewport[1] as usize);
    if right <= x || bottom <= y {
        return;
    }
    encoder.setScissorRect(MTLScissorRect {
        x,
        y,
        width: right - x,
        height: bottom - y,
    });
    encoder.setBlendColorRed_green_blue_alpha(0., 0., 0., lens.opacity);
    let mut values = material(lens);
    values[0] -= origin[0];
    values[1] -= origin[1];
    // SAFETY: Naga emits a 112-byte Material at buffer 0 and a three-vertex
    // full-screen triangle. Metal copies the uniform bytes.
    unsafe {
        encoder.setFragmentBytes_length_atIndex(
            ptr::NonNull::from(&values).cast(),
            mem::size_of_val(&values),
            0,
        );
        encoder.drawPrimitives_vertexStart_vertexCount(MTLPrimitiveType::Triangle, 0, 3);
    }
}
