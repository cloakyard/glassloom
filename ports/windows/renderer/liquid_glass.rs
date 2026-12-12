// Installed beside GPUI's directx_renderer.rs by scripts/prepare.
use super::*;
#[path = "glass_d3d11.rs"]
mod glass_d3d11;
#[cfg(any(not(glass_precompiled), debug_assertions))]
#[path = "glass_shader.rs"]
mod glass_shader;
pub(super) use glass_d3d11::GlassPass;
use glass_d3d11::Target;

// A non-Windows build host cannot run D3DCompile. Such builds keep the
// runtime compiler. Debug builds can also exercise it for paired measurements.
fn shader_bytecode() -> Result<(&'static [u8], &'static [u8])> {
    #[cfg(glass_precompiled)]
    {
        #[cfg(debug_assertions)]
        if std::env::var("GLASSLOOM_D3D11_PROBE").as_deref() == Ok("runtime") {
            return glass_shader::bytecode();
        }
        Ok((
            include_bytes!(concat!(env!("OUT_DIR"), "/glass.vs.dxbc")),
            include_bytes!(concat!(env!("OUT_DIR"), "/glass.ps.dxbc")),
        ))
    }
    #[cfg(not(glass_precompiled))]
    glass_shader::bytecode()
}

fn create_pass(device: &ID3D11Device, target: &ID3D11Texture2D) -> Result<GlassPass> {
    #[cfg(debug_assertions)]
    let start = std::time::Instant::now();
    let bytes = shader_bytecode()?;
    #[cfg(debug_assertions)]
    let loaded = start.elapsed();
    let pass = GlassPass::new(device, target, bytes)?;
    #[cfg(debug_assertions)]
    if let Ok(probe) = std::env::var("GLASSLOOM_D3D11_PROBE") {
        let embedded = cfg!(glass_precompiled) && probe != "runtime";
        eprintln!(
            "glass-d3d11 embedded={embedded} bytecode_us={} pass_us={} vs={} ps={}",
            loaded.as_micros(),
            (start.elapsed() - loaded).as_micros(),
            bytes.0.len(),
            bytes.1.len()
        );
    }
    Ok(pass)
}

impl DirectXRenderer {
    pub(super) fn draw_quads(&mut self, mut quads: &[Quad]) -> Result<()> {
        if !cfg!(feature = "windows-glass") {
            return self.draw_plain_quads(quads);
        }
        while let Some(index) = quads.iter().position(|q| q.glass_scale > 0.) {
            self.draw_plain_quads(&quads[..index])?;
            let lens = &quads[index];
            quads = &quads[index + 1..];
            let pass = self.resources.glass.get_or_init(|| {
                create_pass(&self.devices.device, &self.resources.render_target)
                    .map_err(|err| {
                        log::error!("D3D11 glass unavailable, using solid fill: {err:#}")
                    })
                    .ok()
            });
            if let Some(pass) = pass {
                pass.draw_lens(&self.devices.device_context, &self.resources, lens);
            } else {
                let mut solid = lens.clone();
                let color = if lens.glass_dark != 0 {
                    0x303034
                } else {
                    0xe5e9eb
                };
                solid.background = solid_background(rgb(color)).opacity(lens.background.solid.a);
                self.draw_plain_quads(&[solid])?;
            }
        }
        self.draw_plain_quads(quads)
    }
}

impl GlassPass {
    fn draw_lens(&self, context: &ID3D11DeviceContext, resources: &DirectXResources, q: &Quad) {
        let paint = if (q.glass_members > 1 || q.glass_flags & 2 != 0 || q.glass_spacing < 0.)
            && q.glass_inactive == 0
        {
            let pad = q
                .glass_scale
                .ceil()
                .max(q.glass_group_edge.shadow_outset(q.glass_scale));
            q.bounds.dilate(ScaledPixels(pad))
        } else {
            q.bounds
        };
        let clip = paint.intersect(&q.content_mask.bounds);
        let x = clip.left().0.floor().max(0.);
        let y = clip.top().0.floor().max(0.);
        let right = clip.right().0.ceil().min(resources.width as f32);
        let bottom = clip.bottom().0.ceil().min(resources.height as f32);
        let opacity = q.background.solid.a.clamp(0., 1.);
        if right <= x || bottom <= y || opacity == 0. {
            return;
        }

        // A full triangle in a sub-viewport clips writes. SV_Position remains in
        // swap chain coordinates so the lens can sample outside the clip.
        let viewport = D3D11_VIEWPORT {
            TopLeftX: x,
            TopLeftY: y,
            Width: right - x,
            Height: bottom - y,
            MinDepth: 0.,
            MaxDepth: 1.,
        };
        let hw = q.bounds.size.width.0 * 0.5;
        let hh = q.bounds.size.height.0 * 0.5;
        let [a, b, c] = q.glass_diameters;
        let [falloff, filtering] = q.glass_group_edge.normalized();
        let params: [f32; 28] = [
            q.bounds.left().0 + hw,
            q.bounds.top().0 + hh,
            hw,
            hh,
            q.corner_radii.top_left.0,
            q.glass_scale,
            q.glass_bend,
            q.glass_frost,
            q.glass_strength,
            q.glass_dark as f32,
            q.glass_inactive as f32,
            q.glass_increased_contrast as f32,
            q.glass_brightness,
            q.glass_center_offset,
            q.glass_spacing,
            q.glass_members as f32,
            a,
            b,
            c,
            f32::from(q.glass_flags & 1),
            f32::from((q.glass_flags >> 1) & 1),
            q.glass_finish.rim_width,
            q.glass_finish.highlight,
            q.glass_finish.halo,
            q.glass_finish.saturation,
            falloff,
            filtering,
            q.glass_group_edge.shadow_strength(),
        ];
        self.draw(
            context,
            Target {
                texture: &resources.render_target,
                view: &resources.render_target_view,
                viewport: &resources.viewport,
            },
            viewport,
            &params,
            opacity,
        );
    }
}
