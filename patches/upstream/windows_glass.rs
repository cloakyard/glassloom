// One cache per render target. GPUI replaces the resources on device loss.
use super::*;
use gpui::{GlassBackdrop, ScaledPixels};
#[allow(dead_code)] // The Metal encoder also uses the standalone planning helpers.
#[path = "glass_region.rs"]
mod glass_region;
use glass_region as sampling;
#[path = "glass_d3d11.rs"]
mod glass_d3d11;
use glass_d3d11::{Draw, GlassPass, Target};
include!("glass_params.rs");

#[derive(Default)]
pub(super) struct Glass {
    pass: Option<GlassPass>,
    plan: glass_region::PlanCache,
    draws: Vec<Draw>,
}

impl D3D11Renderer {
    pub(super) fn draw_glass(&mut self, lenses: &[GlassBackdrop]) -> Result<()> {
        lenses
            .chunks(glass_region::WINDOW)
            .try_for_each(|group| self.draw_glass_group(group))
    }

    fn draw_glass_group(&mut self, lenses: &[GlassBackdrop]) -> Result<()> {
        let devices = self.devices.as_ref().context("devices missing")?;
        let resources = self.resources.as_mut().context("resources missing")?;
        let texture = resources
            .render_target
            .as_ref()
            .context("missing glass target")?;
        let glass = &mut resources.glass;
        glass.draws.clear();
        for lens in lenses {
            let paint = lens.bounds.dilate(ScaledPixels(paint_outset(lens)));
            let clip = paint.intersect(&lens.content_mask.bounds);
            let x = clip.left().0.floor().max(0.);
            let y = clip.top().0.floor().max(0.);
            let right = clip.right().0.ceil().min(self.width as f32);
            let bottom = clip.bottom().0.ceil().min(self.height as f32);
            if right > x && bottom > y && lens.opacity > 0. {
                glass.draws.push(Draw {
                    params: material(lens),
                    opacity: lens.opacity,
                    viewport: D3D11_VIEWPORT {
                        TopLeftX: x,
                        TopLeftY: y,
                        Width: right - x,
                        Height: bottom - y,
                        MinDepth: 0.,
                        MaxDepth: 1.,
                    },
                });
            }
        }
        if glass.draws.is_empty() {
            return Ok(());
        }
        if glass.pass.is_none() {
            glass.pass = Some(GlassPass::new(
                &devices.device,
                texture,
                glass_shader::bytecode()?,
            )?);
        }
        let pass = glass.pass.as_ref().unwrap();
        let context = &devices.device_context;
        let view = std::array::from_ref(&resources.render_target_view);
        let viewport = std::array::from_ref(&resources.viewport);
        let size = [self.width, self.height];
        let batches = glass_d3d11::prepare(&mut glass.plan, size, &glass.draws);
        let result = batches.iter().try_for_each(|batch| {
            pass.draw(
                context,
                Target {
                    texture,
                    view,
                    viewport,
                },
                &glass.draws,
                batch,
            )
        });
        // Snapshot draws detach depth. Later opaque and translucent batches
        // still use the same depth values as the earlier quads.
        unsafe { context.OMSetRenderTargets(Some(view), resources.depth_stencil_view.as_ref()) };
        result
    }
}
