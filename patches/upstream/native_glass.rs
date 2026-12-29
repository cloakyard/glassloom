// Diagnostic port for the standalone GPUI Metal renderer. Every lens reads
// the result of the preceding pass, including earlier lenses and their rims.
use super::*;
use gpui::GlassBackdrop;
use objc2_metal::{MTLBlitCommandEncoder, MTLScissorRect};

#[allow(dead_code)]
#[path = "glass_sampling.rs"]
mod sampling;

// Generated from the portable renderer alongside the canonical WGSL shader.
include!("glass_params.rs");

pub(super) struct Glass {
    pipeline: Retained<ProtocolObject<dyn MTLRenderPipelineState>>,
    snapshot: Retained<ProtocolObject<dyn MTLTexture>>,
}

impl Glass {
    pub(super) fn prepare(
        slot: &mut Option<Self>,
        device: &ProtocolObject<dyn MTLDevice>,
        target: &ProtocolObject<dyn MTLTexture>,
    ) -> Result<()> {
        let (width, height) = (target.width(), target.height());
        if slot
            .as_ref()
            .is_some_and(|v| v.snapshot.width() == width && v.snapshot.height() == height)
        {
            return Ok(());
        }
        let descriptor = MTLTextureDescriptor::new();
        descriptor.setPixelFormat(target.pixelFormat());
        descriptor.setStorageMode(MTLStorageMode::Private);
        descriptor.setUsage(MTLTextureUsage::ShaderRead);
        // SAFETY: dimensions match the target. A 1 px target has one mip level.
        unsafe {
            descriptor.setWidth(width);
            descriptor.setHeight(height);
            descriptor
                .setMipmapLevelCount(1 + width.max(height).ilog2().min(sampling::MAX_MIP) as usize);
        }
        let snapshot = device
            .newTextureWithDescriptor(&descriptor)
            .context("allocating glass snapshot")?;
        if let Some(glass) = slot {
            glass.snapshot = snapshot;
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
            target.pixelFormat(),
            true,
        )?;
        *slot = Some(Self { pipeline, snapshot });
        Ok(())
    }

    pub(super) fn copy(
        &self,
        buffer: &ProtocolObject<dyn MTLCommandBuffer>,
        target: &ProtocolObject<dyn MTLTexture>,
    ) -> Result<()> {
        let blit = buffer
            .blitCommandEncoder()
            .context("creating glass blit encoder")?;
        // SAFETY: the source and destination are distinct matching BGRA8 textures.
        // Only copy the first level, then derive the remaining levels on the GPU.
        unsafe {
            blit.copyFromTexture_sourceSlice_sourceLevel_toTexture_destinationSlice_destinationLevel_sliceCount_levelCount(
                target, 0, 0, &self.snapshot, 0, 0, 1, 1,
            );
        }
        if self.snapshot.mipmapLevelCount() > 1 {
            blit.generateMipmapsForTexture(&self.snapshot);
        }
        blit.endEncoding();
        Ok(())
    }

    pub(super) fn draw(
        &self,
        encoder: &ProtocolObject<dyn MTLRenderCommandEncoder>,
        lens: &GlassBackdrop,
    ) {
        let paint = lens.bounds.dilate(ScaledPixels(paint_outset(lens)));
        let clip = paint.intersect(&lens.content_mask.bounds);
        let width = self.snapshot.width();
        let height = self.snapshot.height();
        let x = clip.origin.x.0.floor() as usize;
        let y = clip.origin.y.0.floor() as usize;
        let right = (clip.right().0.ceil() as usize).min(width);
        let bottom = (clip.bottom().0.ceil() as usize).min(height);
        if right <= x || bottom <= y {
            return;
        }
        encoder.setScissorRect(MTLScissorRect {
            x,
            y,
            width: right - x,
            height: bottom - y,
        });
        encoder.setRenderPipelineState(&self.pipeline);
        encoder.setBlendColorRed_green_blue_alpha(0., 0., 0., lens.opacity);
        let values = material(lens);
        // SAFETY: Naga emits a 112-byte Material at buffer 0, snapshot at texture 0
        // and a three-vertex full-screen triangle. Metal copies the uniform bytes.
        unsafe {
            encoder.setFragmentTexture_atIndex(Some(&self.snapshot), 0);
            encoder.setFragmentBytes_length_atIndex(
                ptr::NonNull::from(&values).cast(),
                mem::size_of_val(&values),
                0,
            );
            encoder.drawPrimitives_vertexStart_vertexCount(MTLPrimitiveType::Triangle, 0, 3);
        }
        encoder.setScissorRect(MTLScissorRect {
            x: 0,
            y: 0,
            width,
            height,
        });
    }
}
