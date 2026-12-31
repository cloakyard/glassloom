// Installed beside GPUI's directx_renderer.rs by scripts/prepare.
use super::*;
#[path = "glass_d3d11.rs"]
mod glass_d3d11;
#[path = "glass_region.rs"]
mod glass_region;
#[cfg(any(not(glass_precompiled), debug_assertions))]
#[path = "glass_shader.rs"]
mod glass_shader;
pub(super) use glass_d3d11::GlassPass;
use glass_d3d11::{Draw, Target};
pub(super) use glass_region::PlanCache;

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
    pub(super) fn draw_quads(&mut self, quads: &[Quad]) -> Result<()> {
        if !cfg!(feature = "windows-glass") {
            return self.draw_plain_quads(quads);
        }
        // Separate every intervening ordinary paint, even inside one scene batch.
        for run in quads.chunk_by(|a, b| (a.glass_scale > 0.) == (b.glass_scale > 0.)) {
            if run[0].glass_scale > 0. {
                // A failed batch may need the ordinary quad renderer, which
                // borrows all of self. Return the cache even on that error path.
                let mut plan = std::mem::take(&mut self.resources.glass_plan);
                let result = run
                    .chunks(glass_region::WINDOW)
                    .try_for_each(|window| self.draw_glass_window(window, &mut plan));
                self.resources.glass_plan = plan;
                result?;
            } else {
                self.draw_plain_quads(run)?;
            }
        }
        Ok(())
    }

    fn draw_glass_window(&mut self, window: &[Quad], plan: &mut PlanCache) -> Result<()> {
        let size = [self.resources.width, self.resources.height];
        let mut visible = [0u8; glass_region::WINDOW];
        let mut draws = smallvec::SmallVec::<[Draw; 4]>::new();
        for (index, q) in window.iter().enumerate() {
            if let Some(draw) = glass_draw(&self.resources, q) {
                visible[draws.len()] = index as u8;
                draws.push(draw);
            }
        }
        for batch in glass_d3d11::prepare(plan, size, &draws) {
            let texture = self
                .resources
                .render_target
                .as_ref()
                .context("Missing glass target")?;
            let pass = self.resources.glass.get_or_init(|| {
                create_pass(&self.devices.device, texture)
                    .map_err(|err| {
                        log::error!("D3D11 glass unavailable, using solid fill: {err:#}")
                    })
                    .ok()
            });
            if let Some(pass) = pass {
                let target = Target {
                    texture,
                    view: &self.resources.render_target_view,
                    viewport: &self.resources.viewport,
                };
                match pass.draw(&self.devices.device_context, target, &draws, batch) {
                    Ok(()) => continue,
                    Err(err) => {
                        log::error!("D3D11 backdrop unavailable, using solid fill: {err:#}")
                    }
                }
            }
            // Only this batch failed. Never repaint already composited lenses.
            for i in batch.indices() {
                let mut solid = window[usize::from(visible[i])].clone();
                let color = if solid.glass_dark != 0 {
                    0x303034
                } else {
                    0xe5e9eb
                };
                solid.background = solid_background(rgb(color)).opacity(solid.background.solid.a);
                self.draw_plain_quads(&[solid])?;
            }
        }
        Ok(())
    }
}

fn glass_draw(resources: &DirectXResources, q: &Quad) -> Option<Draw> {
    let paint = if (q.glass_members > 1 || q.glass_flags & 2 != 0 || q.glass_spacing < 0.)
        && q.glass_flags & 4 == 0
        && q.glass_increased_contrast == 0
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
        return None;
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
    let mut params: [f32; 28] = [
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
        f32::from((q.glass_flags >> 2) & 1),
        q.glass_increased_contrast as f32,
        q.glass_brightness,
        q.glass_center_offset,
        q.glass_spacing,
        q.glass_members as f32,
        a,
        b,
        c,
        f32::from(q.glass_flags & 3),
        f32::from(q.glass_group_edge.diffusion) / 255.,
        q.glass_finish.rim_width,
        q.glass_finish.highlight,
        q.glass_finish.halo,
        q.glass_finish.saturation,
        falloff,
        filtering,
        q.glass_group_edge.shadow_strength(),
    ];
    let shape = q.glass_flags & (32 | 64 | 128);
    if shape != 0 {
        let r = &q.corner_radii;
        glass_region::Lens::apply_shape(
            &mut params,
            shape,
            [
                r.top_left.0,
                r.top_right.0,
                r.bottom_right.0,
                r.bottom_left.0,
            ],
        );
    }
    Some(Draw {
        viewport,
        params,
        opacity,
    })
}
