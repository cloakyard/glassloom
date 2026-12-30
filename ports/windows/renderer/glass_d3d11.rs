// Shared by GPUI and the offscreen Direct3D 11 WARP readback test.
use super::glass_region::{self, Lens, Pass};
use anyhow::{Context, Result};
use std::sync::Mutex;
use windows::Win32::Graphics::{Direct3D::D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST, Direct3D11::*};

pub(super) struct Target<'a> {
    pub texture: &'a ID3D11Texture2D,
    pub view: &'a [Option<ID3D11RenderTargetView>; 1],
    pub viewport: &'a [D3D11_VIEWPORT; 1],
}

#[derive(Clone, Copy)]
pub(super) struct Draw {
    pub viewport: D3D11_VIEWPORT,
    pub params: [f32; 28],
    pub opacity: f32,
}

// Cache geometry only. Every pass still reads the current render target.
// Windows has no radial proof tag, so use the shared conservative footprint.
pub(super) fn prepare<'a>(
    cache: &'a mut glass_region::PlanCache,
    size: [u32; 2],
    draws: &[Draw],
) -> &'a [Pass] {
    cache.prepare(size, draws.iter().map(|d| (Lens::from(&d.params), false)))
}

#[cfg(test)]
pub(super) fn plan(size: [u32; 2], draws: &[Draw]) -> impl Iterator<Item = Pass> {
    glass_region::plan(size, draws.iter().map(|d| Lens::from(&d.params)))
}

struct Snapshot {
    size: [u32; 2],
    levels: u32,
    texture: ID3D11Texture2D,
    view: ID3D11ShaderResourceView,
}

pub(crate) struct GlassPass {
    device: ID3D11Device,
    desc: D3D11_TEXTURE2D_DESC,
    snapshots: Mutex<Vec<Snapshot>>,
    sampler: ID3D11SamplerState,
    params: ID3D11Buffer,
    vertex: ID3D11VertexShader,
    pixel: ID3D11PixelShader,
    blend: ID3D11BlendState,
}

impl GlassPass {
    pub(super) fn new(
        device: &ID3D11Device,
        target: &ID3D11Texture2D,
        (vs, ps): (&[u8], &[u8]),
    ) -> Result<Self> {
        // Snapshot is independent of the swap chain and never aliases an active RTV.
        let mut desc = D3D11_TEXTURE2D_DESC::default();
        unsafe { target.GetDesc(&mut desc) };
        anyhow::ensure!(
            desc.SampleDesc.Count == 1 && desc.ArraySize == 1,
            "Unsupported swap chain layout"
        );
        let support = unsafe { device.CheckFormatSupport(desc.Format)? };
        anyhow::ensure!(
            support & D3D11_FORMAT_SUPPORT_MIP_AUTOGEN.0 as u32 != 0,
            "Missing automatic mipmaps"
        );
        desc.MipLevels = desc.Width.max(desc.Height).ilog2().min(4) + 1;
        desc.Usage = D3D11_USAGE_DEFAULT;
        desc.BindFlags = (D3D11_BIND_SHADER_RESOURCE | D3D11_BIND_RENDER_TARGET).0 as u32;
        desc.CPUAccessFlags = 0;
        desc.MiscFlags = D3D11_RESOURCE_MISC_GENERATE_MIPS.0 as u32;
        let mut sampler = None;
        let mut params = None;
        let mut blend = None;
        let mut blend_desc = D3D11_BLEND_DESC::default();
        let rt = &mut blend_desc.RenderTarget[0];
        rt.BlendEnable = true.into();
        rt.SrcBlend = D3D11_BLEND_BLEND_FACTOR;
        rt.DestBlend = D3D11_BLEND_INV_BLEND_FACTOR;
        rt.BlendOp = D3D11_BLEND_OP_ADD;
        rt.SrcBlendAlpha = rt.SrcBlend;
        rt.DestBlendAlpha = rt.DestBlend;
        rt.BlendOpAlpha = rt.BlendOp;
        rt.RenderTargetWriteMask = D3D11_COLOR_WRITE_ENABLE_ALL.0 as u8;
        unsafe {
            device.CreateSamplerState(
                &D3D11_SAMPLER_DESC {
                    Filter: D3D11_FILTER_MIN_MAG_MIP_LINEAR,
                    AddressU: D3D11_TEXTURE_ADDRESS_CLAMP,
                    AddressV: D3D11_TEXTURE_ADDRESS_CLAMP,
                    AddressW: D3D11_TEXTURE_ADDRESS_CLAMP,
                    MaxAnisotropy: 1,
                    ComparisonFunc: D3D11_COMPARISON_ALWAYS,
                    MaxLOD: (desc.MipLevels - 1) as f32,
                    ..Default::default()
                },
                Some(&mut sampler),
            )?;
            device.CreateBuffer(
                &D3D11_BUFFER_DESC {
                    ByteWidth: std::mem::size_of::<[f32; 32]>() as u32,
                    Usage: D3D11_USAGE_DEFAULT,
                    BindFlags: D3D11_BIND_CONSTANT_BUFFER.0 as u32,
                    ..Default::default()
                },
                None,
                Some(&mut params),
            )?;
            device.CreateBlendState(&blend_desc, Some(&mut blend))?;
            let mut vertex = None;
            let mut pixel = None;
            device.CreateVertexShader(vs, None, Some(&mut vertex))?;
            device.CreatePixelShader(ps, None, Some(&mut pixel))?;
            Ok(Self {
                device: device.clone(),
                desc,
                snapshots: Mutex::new(Vec::new()),
                sampler: sampler.context("Creating glass sampler")?,
                params: params.context("Creating glass parameters")?,
                vertex: vertex.context("Creating glass vertex shader")?,
                pixel: pixel.context("Creating glass pixel shader")?,
                blend: blend.context("Creating glass blend state")?,
            })
        }
    }

    fn snapshot(&self, [w, h]: [u32; 2], levels: u32) -> Result<Snapshot> {
        let desc = D3D11_TEXTURE2D_DESC {
            Width: w,
            Height: h,
            MipLevels: levels,
            MiscFlags: if levels == 1 { 0 } else { self.desc.MiscFlags },
            ..self.desc
        };
        let mut texture = None;
        let mut view = None;
        unsafe {
            self.device
                .CreateTexture2D(&desc, None, Some(&mut texture))?;
            let texture = texture.context("Creating glass texture")?;
            self.device
                .CreateShaderResourceView(&texture, None, Some(&mut view))?;
            Ok(Snapshot {
                size: [w, h],
                levels,
                texture,
                view: view.context("Creating glass texture view")?,
            })
        }
    }

    // Grow each size only when a deeper pass needs it. A Clear/Frosted
    // transition must not keep allocating or evict unrelated snapshots.
    fn acquire<'a>(
        &self,
        cache: &'a mut Vec<Snapshot>,
        size: [u32; 2],
        levels: u32,
    ) -> Result<&'a Snapshot> {
        if let Some(i) = cache.iter().position(|s| s.size == size) {
            if cache[i].levels < levels {
                cache[i] = self.snapshot(size, levels)?;
            }
            let hit = cache.remove(i);
            cache.push(hit);
        } else {
            let area = |[w, h]: [u32; 2]| u64::from(w) * u64::from(h);
            let budget = area([self.desc.Width, self.desc.Height]);
            let mut pixels = area(size) + cache.iter().map(|s| area(s.size)).sum::<u64>();
            while !cache.is_empty() && (cache.len() >= 4 || pixels > budget) {
                pixels -= area(cache.remove(0).size);
            }
            cache.push(self.snapshot(size, levels)?);
        }
        Ok(cache.last().unwrap())
    }

    pub(super) fn draw(
        &self,
        context: &ID3D11DeviceContext,
        target: Target<'_>,
        draws: &[Draw],
        pass: &Pass,
    ) -> Result<()> {
        let [x, y, w, h] = pass.copy;
        let mut cache = self.snapshots.lock().unwrap();
        let snapshot = self.acquire(&mut cache, [w, h], pass.mip_levels)?;
        // Keep texture size, mip grid and UV origin stable. Only the union
        // of guarded shader reads needs new pixels in a reused snapshot.
        let [left, top, width, height] = pass.blit;
        let source = D3D11_BOX {
            left,
            top,
            front: 0,
            right: left + width,
            bottom: top + height,
            back: 1,
        };
        // Allocation can fail. Do all fallible work before unbinding the RTV.
        unsafe {
            context.OMSetRenderTargets(None, None);
            context.PSSetShaderResources(0, Some(&[None]));
            context.CopySubresourceRegion(
                &snapshot.texture,
                0,
                left - x,
                top - y,
                0,
                target.texture,
                0,
                Some(&source),
            );
            if pass.mip_levels > 1 {
                context.GenerateMips(&snapshot.view);
            }
            context.OMSetRenderTargets(Some(target.view), None);
            context.IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
            context.VSSetShader(&self.vertex, None);
            context.PSSetShader(&self.pixel, None);
            context.PSSetShaderResources(0, Some(&[Some(snapshot.view.clone())]));
            context.PSSetSamplers(1, Some(&[Some(self.sampler.clone())]));
            context.PSSetConstantBuffers(2, Some(&[Some(self.params.clone())]));
            for i in pass.indices() {
                let draw = &draws[i];
                // Translate the lens center and SV_Position by the same
                // origin. Scissoring stays in swap-chain coordinates.
                let mut constants = [0_f32; 32];
                constants[..28].copy_from_slice(&draw.params);
                constants[0] -= x as f32;
                constants[1] -= y as f32;
                constants[28] = x as f32;
                constants[29] = y as f32;
                context.UpdateSubresource(&self.params, 0, None, constants.as_ptr().cast(), 0, 0);
                context.RSSetViewports(Some(&[draw.viewport]));
                context.OMSetBlendState(&self.blend, Some(&[draw.opacity; 4]), u32::MAX);
                context.Draw(3, 0);
            }
            context.PSSetShaderResources(0, Some(&[None]));
            context.PSSetSamplers(1, Some(&[None]));
            context.PSSetConstantBuffers(2, Some(&[None]));
            context.RSSetViewports(Some(target.viewport));
        }
        Ok(())
    }
}
