// Shared by GPUI and the offscreen Direct3D 11 WARP readback test.
use anyhow::{Context, Result};
use windows::{
    Win32::Graphics::{
        Direct3D::{Fxc::D3DCompile, *},
        Direct3D11::*,
    },
    core::PCSTR,
};

pub(super) struct Target<'a> {
    pub texture: &'a ID3D11Texture2D,
    pub view: &'a [Option<ID3D11RenderTargetView>; 1],
    pub viewport: &'a [D3D11_VIEWPORT; 1],
}

pub(crate) struct GlassPass {
    snapshot: ID3D11Texture2D,
    view: ID3D11ShaderResourceView,
    sampler: ID3D11SamplerState,
    params: ID3D11Buffer,
    vertex: ID3D11VertexShader,
    pixel: ID3D11PixelShader,
    blend: ID3D11BlendState,
}

fn compile(entry: &std::ffi::CStr, profile: &std::ffi::CStr) -> Result<Vec<u8>> {
    let source = include_bytes!("glass.hlsl");
    let mut blob = None;
    let mut errors = None;
    // D3DCompile takes the explicit source length. Entry and profile are nul terminated.
    unsafe {
        let result = D3DCompile(
            source.as_ptr().cast(),
            source.len(),
            PCSTR::null(),
            None,
            None,
            PCSTR(entry.as_ptr().cast()),
            PCSTR(profile.as_ptr().cast()),
            0,
            0,
            &mut blob,
            Some(&mut errors),
        );
        let bytes = |blob: &ID3DBlob| {
            std::slice::from_raw_parts(blob.GetBufferPointer().cast::<u8>(), blob.GetBufferSize())
                .to_vec()
        };
        result.with_context(|| {
            errors
                .as_ref()
                .map(|b| String::from_utf8_lossy(&bytes(b)).into_owned())
                .unwrap_or_else(|| "Compiling GPUI glass".into())
        })?;
        Ok(bytes(&blob.context("D3DCompile returned no shader")?))
    }
}

impl GlassPass {
    pub(super) fn new(device: &ID3D11Device, target: &ID3D11Texture2D) -> Result<Self> {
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
        let mut snapshot = None;
        let mut view = None;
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
            device.CreateTexture2D(&desc, None, Some(&mut snapshot))?;
            let snapshot = snapshot.context("Creating glass texture")?;
            device.CreateShaderResourceView(&snapshot, None, Some(&mut view))?;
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
                    ByteWidth: std::mem::size_of::<[f32; 24]>() as u32,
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
            device.CreateVertexShader(&compile(c"vertex", c"vs_4_1")?, None, Some(&mut vertex))?;
            device.CreatePixelShader(&compile(c"fragment", c"ps_4_1")?, None, Some(&mut pixel))?;
            Ok(Self {
                snapshot,
                view: view.context("Creating glass texture view")?,
                sampler: sampler.context("Creating glass sampler")?,
                params: params.context("Creating glass parameters")?,
                vertex: vertex.context("Creating glass vertex shader")?,
                pixel: pixel.context("Creating glass pixel shader")?,
                blend: blend.context("Creating glass blend state")?,
            })
        }
    }

    pub(super) fn draw(
        &self,
        context: &ID3D11DeviceContext,
        target: Target<'_>,
        viewport: D3D11_VIEWPORT,
        params: &[f32; 24],
        opacity: f32,
    ) {
        // Keep this sequence infallible after unbinding the current target.
        unsafe {
            context.OMSetRenderTargets(None, None);
            context.PSSetShaderResources(0, Some(&[None]));
            context.CopySubresourceRegion(&self.snapshot, 0, 0, 0, 0, target.texture, 0, None);
            context.GenerateMips(&self.view);
            context.OMSetRenderTargets(Some(target.view), None);
            context.UpdateSubresource(&self.params, 0, None, params.as_ptr().cast(), 0, 0);
            context.IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
            context.RSSetViewports(Some(&[viewport]));
            context.VSSetShader(&self.vertex, None);
            context.PSSetShader(&self.pixel, None);
            context.PSSetShaderResources(0, Some(&[Some(self.view.clone())]));
            context.PSSetSamplers(1, Some(&[Some(self.sampler.clone())]));
            context.PSSetConstantBuffers(2, Some(&[Some(self.params.clone())]));
            context.OMSetBlendState(&self.blend, Some(&[opacity; 4]), u32::MAX);
            context.Draw(3, 0);
            context.PSSetShaderResources(0, Some(&[None]));
            context.PSSetSamplers(1, Some(&[None]));
            context.PSSetConstantBuffers(2, Some(&[None]));
            context.RSSetViewports(Some(target.viewport));
        }
    }
}
