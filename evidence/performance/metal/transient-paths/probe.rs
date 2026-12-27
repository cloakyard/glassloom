// measure.py supplies the production methods, types and pipeline below.
#![allow(deprecated, unexpected_cfgs, unused_mut)]
use cocoa::foundation::NSSize;
use foreign_types::ForeignType;
use gpui::{Background, Bounds, DevicePixels, Point, ScaledPixels, Size, point, px, rgba, size};
use metal::{Device, MTLPixelFormat, MTLStorageMode, MTLTextureUsage, MetalLayer, Texture};
use objc::{msg_send, rc::autoreleasepool, sel, sel_impl};
#[cfg(uploader)]
use std::mem;
#[cfg(not(uploader))]
use std::{ffi::c_void, mem::size_of_val};

#[cfg(uploader)]
mod fixtures;
#[cfg(uploader)]
mod glass_paths;
#[cfg(uploader)]
use fixtures::Path;

// TYPES_AND_PIPELINE

struct Scene {
    paths: Vec<()>,
}
struct Pacing;
impl Pacing {
    fn invalidate(&self) {}
}

struct MetalRenderer {
    layer: MetalLayer,
    device: Device,
    pacing: Pacing,
    path_intermediate_texture: Option<Texture>,
    path_intermediate_msaa_texture: Option<Texture>,
    path_sample_count: u32,
    #[cfg(uploader)]
    paths_rasterization_pipeline_state: metal::RenderPipelineState,
}

impl MetalRenderer {
    fn layer(&self) -> &metal::MetalLayerRef {
        &self.layer
    }

    // TARGET_METHODS

    fn render(
        &self,
        viewport: Size<DevicePixels>,
        #[cfg(not(uploader))] pipeline: &metal::RenderPipelineStateRef,
        second: bool,
    ) -> Vec<u8> {
        let intermediate_texture = self.path_intermediate_texture.as_ref().unwrap();
        let queue = self.device.new_command_queue();
        let command_buffer = queue.new_command_buffer();

        #[cfg(uploader)]
        let _instances = {
            let paths = fixtures::paths(viewport, second);
            let mut buffer = fixtures::buffer(&self.device, &paths);
            // The previous draw ended at a deliberately unaligned offset.
            let mut offset = 141;
            assert!(self.draw_paths_to_intermediate(
                &paths,
                &mut buffer,
                &mut offset,
                viewport,
                command_buffer,
            ));
            assert_eq!(offset, buffer.size);
            buffer.metal_buffer.did_modify_range(metal::NSRange {
                location: 0,
                length: offset as _,
            });
            buffer
        };

        #[cfg(not(uploader))]
        {
            // PATH_ATTACHMENT

            command_encoder.set_render_pipeline_state(pipeline);
            let vertices = path_vertices(viewport, second);
            let bytes = size_of_val(&vertices) as u64;
            let data = vertices.as_ptr().cast::<c_void>();
            let index = PathRasterizationInputIndex::Vertices as u64;
            command_encoder.set_vertex_bytes(index, bytes, data);
            command_encoder.set_fragment_bytes(index, bytes, data);
            command_encoder.set_vertex_bytes(
                PathRasterizationInputIndex::ViewportSize as u64,
                size_of_val(&viewport) as u64,
                (&viewport as *const Size<DevicePixels>).cast(),
            );
            command_encoder.draw_primitives(
                metal::MTLPrimitiveType::Triangle,
                0,
                vertices.len() as u64,
            );
            command_encoder.end_encoding();
        }
        // Read only the resolve. Strip the row padding for odd widths.
        let w = intermediate_texture.width();
        let h = intermediate_texture.height();
        let stride = (4 * w).div_ceil(256) * 256;
        let buffer = self
            .device
            .new_buffer(stride * h, metal::MTLResourceOptions::StorageModeShared);
        let blit = command_buffer.new_blit_command_encoder();
        blit.copy_from_texture_to_buffer(
            intermediate_texture,
            0,
            0,
            metal::MTLOrigin { x: 0, y: 0, z: 0 },
            metal::MTLSize {
                width: w,
                height: h,
                depth: 1,
            },
            &buffer,
            0,
            stride,
            stride * h,
            metal::MTLBlitOption::empty(),
        );
        blit.end_encoding();
        command_buffer.commit();
        command_buffer.wait_until_completed();
        assert_eq!(
            command_buffer.status(),
            metal::MTLCommandBufferStatus::Completed
        );
        let data = unsafe {
            std::slice::from_raw_parts(buffer.contents().cast::<u8>(), (stride * h) as usize)
        };
        let mut result = Vec::with_capacity((4 * w * h) as usize);
        for row in data.chunks_exact(stride as usize) {
            result.extend_from_slice(&row[..(4 * w) as usize]);
        }
        result
    }
}

// Solid triangle and quadratic edge using GPUI's path shader conventions.
// Move both on reuse to exercise transparent clears and repeated resolves.
#[cfg(not(uploader))]
fn path_vertices(viewport: Size<DevicePixels>, second: bool) -> [PathRasterizationVertex; 6] {
    let w = viewport.width.0 as f32;
    let h = viewport.height.0 as f32;
    let bounds = Bounds::new(point(px(0.), px(0.)), size(px(w), px(h))).scale(1.);
    let vertex = |x: f32, y, u, v, color| PathRasterizationVertex {
        xy_position: point(px(w * if second { 1. - x } else { x }), px(h * y)).scale(1.),
        st_position: point(u, v),
        color: rgba(color).into(),
        bounds,
    };
    [
        vertex(0.071, 0.14, 0., 1., 0x1875ceff),
        vertex(0.768, 0.28, 0., 1., 0x1875ceff),
        vertex(0.167, 0.87, 0., 1., 0x1875ceff),
        vertex(0.146, 0.58, 0., 0., 0xea7d3ba0),
        vertex(0.881, 0.03, 0.5, 0., 0xea7d3ba0),
        vertex(0.837, 0.96, 1., 1., 0xea7d3ba0),
    ]
}

type Prepare = fn(&mut MetalRenderer, &Scene, Size<DevicePixels>);

fn main() {
    let gpu = Device::system_default().expect("Metal device required");
    println!("{}", gpu.name());
    #[cfg(compact)]
    fixtures::check_batches(&gpu);
    let library = gpu
        .new_library_with_source(
            include_str!("stitched_shaders.metal"),
            &metal::CompileOptions::new(),
        )
        .unwrap();
    let pipeline = build_path_rasterization_pipeline_state(
        &gpu,
        &library,
        "paths_rasterization",
        "path_rasterization_vertex",
        "path_rasterization_fragment",
        MTLPixelFormat::BGRA8Unorm,
        PATH_SAMPLE_COUNT,
    );
    let cases: [(&str, Prepare); 4] = [
        ("private", MetalRenderer::prepare_private),
        (
            "production",
            MetalRenderer::prepare_path_intermediate_textures,
        ),
        ("unsupported", MetalRenderer::prepare_unsupported),
        ("declined", MetalRenderer::prepare_declined),
    ];
    for (width, height) in [(1920, 1080), (3840, 2160), (513, 351)] {
        for (mode, prepare) in cases {
            let layer = MetalLayer::new();
            layer.set_device(&gpu);
            let mut renderer = MetalRenderer {
                device: gpu.clone(),
                layer,
                pacing: Pacing,
                path_sample_count: PATH_SAMPLE_COUNT,
                #[cfg(uploader)]
                paths_rasterization_pipeline_state: pipeline.clone(),
                path_intermediate_texture: None,
                path_intermediate_msaa_texture: None,
            };
            let full = size(DevicePixels(width), DevicePixels(height));
            let half = size(DevicePixels(width / 2), DevicePixels(height / 2));
            let empty = Scene { paths: vec![] };
            let paths = Scene { paths: vec![()] };
            let mut first = None;
            for (step, viewport, scene) in [
                ("empty", full, &empty),
                ("first", full, &paths),
                ("reuse", full, &paths),
                ("resize", half, &empty),
                ("smaller", half, &paths),
            ] {
                if matches!(step, "empty" | "reuse" | "resize") {
                    renderer.update_drawable_size(viewport);
                }
                prepare(&mut renderer, scene, viewport);
                if scene.paths.is_empty() {
                    assert!(renderer.path_intermediate_texture.is_none());
                    assert!(renderer.path_intermediate_msaa_texture.is_none());
                    continue;
                }

                let resolve = renderer.path_intermediate_texture.as_ref().unwrap();
                let msaa = renderer.path_intermediate_msaa_texture.as_ref().unwrap();
                let (w, h) = (viewport.width.0 as u64, viewport.height.0 as u64);
                for (target, samples) in [(resolve, 1), (msaa, 4)] {
                    assert_eq!(
                        (target.width(), target.height(), target.sample_count()),
                        (w, h, samples)
                    );
                    assert_eq!(target.pixel_format(), MTLPixelFormat::BGRA8Unorm);
                }
                assert!(
                    resolve
                        .usage()
                        .contains(MTLTextureUsage::ShaderRead | MTLTextureUsage::RenderTarget)
                );
                if mode != "private" {
                    assert_eq!(msaa.usage(), MTLTextureUsage::RenderTarget);
                }
                if mode != "production" {
                    assert_eq!(msaa.storage_mode(), MTLStorageMode::Private);
                }
                if step == "first" {
                    first = Some((resolve.clone(), msaa.clone()));
                } else if step == "reuse" {
                    let (previous, previous_msaa) = first.take().unwrap();
                    assert_eq!(resolve.as_ptr(), previous.as_ptr());
                    assert_eq!(msaa.as_ptr(), previous_msaa.as_ptr());
                }

                let image = autoreleasepool(|| {
                    renderer.render(
                        viewport,
                        #[cfg(not(uploader))]
                        &pipeline,
                        step == "reuse",
                    )
                });
                let file = format!("{width}-{step}.bgra");
                if mode == "private" {
                    std::fs::write(file, &image).unwrap();
                } else {
                    let before = std::fs::read(file).unwrap();
                    assert!(
                        before == image,
                        "different BGRA bytes at {mode} {width} {step}"
                    );
                }
                println!(
                    "{mode} {width} {step} {w} {h} {:?} {} {}",
                    msaa.storage_mode(),
                    resolve.allocated_size(),
                    msaa.allocated_size()
                );
            }
        }
    }
}
