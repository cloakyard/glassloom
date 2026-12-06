// Installed into the pinned gpui_wgpu by scripts/prepare-linux.
use gpui::GlassBackdrop;
use wgpu::{self as gpu, util::DeviceExt};

pub(crate) struct GlassTarget {
    color: gpu::Texture,
    pub(crate) view: gpu::TextureView,
    snapshot: gpu::Texture,
    snapshot_view: gpu::TextureView,
    sampler: gpu::Sampler,
    mips: Vec<(gpu::BindGroup, gpu::TextureView)>,
    present_group: gpu::BindGroup,
    copy: gpu::RenderPipeline,
    lens: gpu::RenderPipeline,
}

fn pipeline(
    device: &gpu::Device,
    name: &str,
    source: &str,
    format: gpu::TextureFormat,
    blend: Option<gpu::BlendState>,
) -> gpu::RenderPipeline {
    let shader = device.create_shader_module(gpu::ShaderModuleDescriptor {
        label: Some(name),
        source: gpu::ShaderSource::Wgsl(source.into()),
    });
    device.create_render_pipeline(&gpu::RenderPipelineDescriptor {
        label: Some(name),
        layout: None,
        vertex: gpu::VertexState {
            module: &shader,
            entry_point: Some("vertex"),
            buffers: &[],
            compilation_options: Default::default(),
        },
        fragment: Some(gpu::FragmentState {
            module: &shader,
            entry_point: Some("fragment"),
            targets: &[Some(gpu::ColorTargetState {
                format,
                blend,
                write_mask: gpu::ColorWrites::ALL,
            })],
            compilation_options: Default::default(),
        }),
        primitive: Default::default(),
        depth_stencil: None,
        multisample: Default::default(),
        multiview_mask: None,
        cache: None,
    })
}

fn group(
    device: &gpu::Device,
    pipeline: &gpu::RenderPipeline,
    view: &gpu::TextureView,
    sampler: &gpu::Sampler,
    material: Option<&gpu::Buffer>,
) -> gpu::BindGroup {
    let mut entries = vec![
        gpu::BindGroupEntry {
            binding: 0,
            resource: gpu::BindingResource::TextureView(view),
        },
        gpu::BindGroupEntry {
            binding: 1,
            resource: gpu::BindingResource::Sampler(sampler),
        },
    ];
    if let Some(buffer) = material {
        entries.push(gpu::BindGroupEntry {
            binding: 2,
            resource: buffer.as_entire_binding(),
        });
    }
    device.create_bind_group(&gpu::BindGroupDescriptor {
        label: Some("glass input"),
        layout: &pipeline.get_bind_group_layout(0),
        entries: &entries,
    })
}

fn pass<'a>(
    encoder: &'a mut gpu::CommandEncoder,
    view: &gpu::TextureView,
    load: gpu::LoadOp<gpu::Color>,
) -> gpu::RenderPass<'a> {
    encoder.begin_render_pass(&gpu::RenderPassDescriptor {
        label: Some("glass composite"),
        color_attachments: &[Some(gpu::RenderPassColorAttachment {
            view,
            depth_slice: None,
            resolve_target: None,
            ops: gpu::Operations {
                load,
                store: gpu::StoreOp::Store,
            },
        })],
        ..Default::default()
    })
}

impl GlassTarget {
    pub(crate) fn matches(&self, (width, height): (u32, u32), format: gpu::TextureFormat) -> bool {
        self.color.width() == width
            && self.color.height() == height
            && self.color.format() == format
    }

    pub(crate) fn new(
        device: &gpu::Device,
        (width, height): (u32, u32),
        format: gpu::TextureFormat,
    ) -> Self {
        let levels = (width.max(height).ilog2() + 1).min(5);
        let texture = |label, mip_level_count, extra| {
            device.create_texture(&gpu::TextureDescriptor {
                label: Some(label),
                size: gpu::Extent3d {
                    width,
                    height,
                    depth_or_array_layers: 1,
                },
                mip_level_count,
                sample_count: 1,
                dimension: gpu::TextureDimension::D2,
                format,
                usage: gpu::TextureUsages::RENDER_ATTACHMENT
                    | gpu::TextureUsages::TEXTURE_BINDING
                    | extra,
                view_formats: &[],
            })
        };
        let color = texture("glass scene", 1, gpu::TextureUsages::COPY_SRC);
        let view = color.create_view(&Default::default());
        let snapshot = texture("glass backdrop", levels, gpu::TextureUsages::COPY_DST);
        let snapshot_view = snapshot.create_view(&Default::default());
        let sampler = device.create_sampler(&gpu::SamplerDescriptor {
            mag_filter: gpu::FilterMode::Linear,
            min_filter: gpu::FilterMode::Linear,
            mipmap_filter: gpu::MipmapFilterMode::Linear,
            ..Default::default()
        });
        let copy = pipeline(
            device,
            "glass mip and present",
            include_str!("copy.wgsl"),
            format,
            None,
        );
        let alpha = gpu::BlendComponent {
            src_factor: gpu::BlendFactor::Constant,
            dst_factor: gpu::BlendFactor::OneMinusConstant,
            operation: gpu::BlendOperation::Add,
        };
        let lens = pipeline(
            device,
            "liquid glass",
            include_str!("glass.wgsl"),
            format,
            Some(gpu::BlendState {
                color: alpha,
                alpha,
            }),
        );
        let present_group = group(device, &copy, &view, &sampler, None);
        let mip = |level| {
            snapshot.create_view(&gpu::TextureViewDescriptor {
                base_mip_level: level,
                mip_level_count: Some(1),
                ..Default::default()
            })
        };
        let mips = (1..levels)
            .map(|level| {
                (
                    group(device, &copy, &mip(level - 1), &sampler, None),
                    mip(level),
                )
            })
            .collect();
        Self {
            color,
            view,
            snapshot,
            snapshot_view,
            sampler,
            mips,
            present_group,
            copy,
            lens,
        }
    }

    pub(crate) fn draw(
        &self,
        device: &gpu::Device,
        encoder: &mut gpu::CommandEncoder,
        lens: &GlassBackdrop,
    ) {
        // Match the Metal raster extent while keeping the original lens and clip.
        let paint = if (lens.members > 1 || lens.button) && !lens.inactive {
            lens.bounds.dilate(gpui::ScaledPixels(lens.scale.ceil()))
        } else {
            lens.bounds
        };
        let rect = paint.intersect(&lens.content_mask.bounds);
        let x = rect.origin.x.0.floor().max(0.) as u32;
        let y = rect.origin.y.0.floor().max(0.) as u32;
        let right = (rect.right().0.ceil() as u32).min(self.color.width());
        let bottom = (rect.bottom().0.ceil() as u32).min(self.color.height());
        if right <= x || bottom <= y {
            return;
        }

        encoder.copy_texture_to_texture(
            self.color.as_image_copy(),
            self.snapshot.as_image_copy(),
            self.color.size(),
        );
        for (source, target) in &self.mips {
            let mut pass = pass(encoder, target, gpu::LoadOp::Clear(gpu::Color::TRANSPARENT));
            pass.set_pipeline(&self.copy);
            pass.set_bind_group(0, source, &[]);
            pass.draw(0..3, 0..1);
        }
        let bounds = lens.bounds;
        let half = [bounds.size.width.0 * 0.5, bounds.size.height.0 * 0.5];
        let params = [
            bounds.origin.x.0 + half[0],
            bounds.origin.y.0 + half[1],
            half[0],
            half[1],
            lens.radius,
            lens.scale,
            lens.bend,
            lens.frost,
            lens.strength,
            if lens.dark { 1. } else { 0. },
            if lens.inactive { 1. } else { 0. },
            0., // The Linux preview currently uses standard contrast.
            lens.brightness,
            lens.center_offset,
            lens.spacing,
            f32::from(lens.members),
            lens.diameters[0],
            lens.diameters[1],
            lens.diameters[2],
            f32::from(lens.vertical),
            f32::from(lens.button),
            0., 0., 0., // Pad the uniform to its 16-byte alignment.
        ];
        let buffer = device.create_buffer_init(&gpu::util::BufferInitDescriptor {
            label: Some("glass material"),
            contents: bytemuck::cast_slice(&params),
            usage: gpu::BufferUsages::UNIFORM,
        });
        let group = group(
            device,
            &self.lens,
            &self.snapshot_view,
            &self.sampler,
            Some(&buffer),
        );
        let mut pass = pass(encoder, &self.view, gpu::LoadOp::Load);
        pass.set_pipeline(&self.lens);
        let a = f64::from(lens.opacity);
        pass.set_blend_constant(gpu::Color {
            r: a,
            g: a,
            b: a,
            a,
        });
        pass.set_scissor_rect(x, y, right - x, bottom - y);
        pass.set_bind_group(0, &group, &[]);
        pass.draw(0..3, 0..1);
    }

    pub(crate) fn present(&self, encoder: &mut gpu::CommandEncoder, target: &gpu::TextureView) {
        let mut pass = pass(encoder, target, gpu::LoadOp::Clear(gpu::Color::TRANSPARENT));
        pass.set_pipeline(&self.copy);
        pass.set_bind_group(0, &self.present_group, &[]);
        pass.draw(0..3, 0..1);
    }
}
