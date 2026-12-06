//! Exercise the production shader compiler, snapshot and draw calls on Windows
//! without a swap chain. A missing shader must fail here, never fall back.
#![cfg(all(target_os = "windows", feature = "windows-glass"))]

#[path = "../../../ports/windows/renderer/glass_d3d11.rs"]
mod glass_d3d11;

use anyhow::{Context, Result};
use glass_d3d11::{GlassPass, Target};
use windows::Win32::{
    Foundation::HMODULE,
    Graphics::{Direct3D::*, Direct3D11::*, Dxgi::Common::*},
};

#[test]
fn warp_reads_prior_paints_and_respects_clip_and_opacity() -> Result<()> {
    let mut device = None;
    let mut context = None;
    unsafe {
        D3D11CreateDevice(
            None,
            D3D_DRIVER_TYPE_WARP,
            HMODULE::default(),
            D3D11_CREATE_DEVICE_BGRA_SUPPORT,
            Some(&[D3D_FEATURE_LEVEL_10_1]),
            D3D11_SDK_VERSION,
            Some(&mut device),
            None,
            Some(&mut context),
        )?;
    }
    let device = device.context("WARP device")?;
    let context = context.context("Immediate context")?;
    // Match GPUI's rasterizer. Its fullscreen triangle is double-sided.
    let mut rasterizer = None;
    unsafe {
        device.CreateRasterizerState(
            &D3D11_RASTERIZER_DESC {
                FillMode: D3D11_FILL_SOLID,
                CullMode: D3D11_CULL_NONE,
                DepthClipEnable: true.into(),
                ..Default::default()
            },
            Some(&mut rasterizer),
        )?;
        context.RSSetState(rasterizer.as_ref());
    }
    for (width, height) in [(160, 96), (237, 121), (160, 96)] {
        check_target(&device, &context, width, height)?;
    }
    Ok(())
}

fn check_target(
    device: &ID3D11Device,
    context: &ID3D11DeviceContext,
    w: u32,
    h: u32,
) -> Result<()> {
    let desc = D3D11_TEXTURE2D_DESC {
        Width: w,
        Height: h,
        MipLevels: 1,
        ArraySize: 1,
        Format: DXGI_FORMAT_B8G8R8A8_UNORM,
        SampleDesc: DXGI_SAMPLE_DESC {
            Count: 1,
            Quality: 0,
        },
        Usage: D3D11_USAGE_DEFAULT,
        BindFlags: D3D11_BIND_RENDER_TARGET.0 as u32,
        ..Default::default()
    };
    let mut target = None;
    let mut staging = None;
    let mut view = None;
    unsafe {
        device.CreateTexture2D(&desc, None, Some(&mut target))?;
        device.CreateTexture2D(
            &D3D11_TEXTURE2D_DESC {
                Usage: D3D11_USAGE_STAGING,
                BindFlags: 0,
                CPUAccessFlags: D3D11_CPU_ACCESS_READ.0 as u32,
                ..desc
            },
            None,
            Some(&mut staging),
        )?;
        device.CreateRenderTargetView(
            target.as_ref().context("Color texture")?,
            None,
            Some(&mut view),
        )?;
    }
    let texture = target.context("Color texture")?;
    let staging = staging.context("Staging texture")?;
    let views = [view];
    let pass = GlassPass::new(device, &texture)?;
    let full = [D3D11_VIEWPORT {
        Width: w as f32,
        Height: h as f32,
        MaxDepth: 1.,
        ..Default::default()
    }];
    let left = D3D11_VIEWPORT {
        Width: (w / 2) as f32,
        ..full[0]
    };
    let input: Vec<u8> = (0..w * h)
        .flat_map(|i| {
            if (i % w) / 5 % 2 == 0 {
                [53, 156, 220, 255]
            } else {
                [207, 72, 23, 255]
            }
        })
        .collect();
    let reset = || unsafe {
        context.OMSetRenderTargets(None, None);
        context.UpdateSubresource(&texture, 0, None, input.as_ptr().cast(), w * 4, 0);
        context.OMSetRenderTargets(Some(&views), None);
    };
    let draw = |clip, strength: f32, opacity| {
        let mut params = [0.; 24];
        let frost = if strength == 1. { 30. } else { 8. };
        params[..9].copy_from_slice(&[
            w as f32 / 2.,
            h as f32 / 2.,
            68.,
            34.,
            34.,
            1.,
            45.,
            frost,
            strength,
        ]);
        params[15] = 1.;
        pass.draw(
            context,
            Target {
                texture: &texture,
                view: &views,
                viewport: &full,
            },
            clip,
            &params,
            opacity,
        );
    };
    let read = || -> Result<Vec<u8>> {
        let mut data = vec![0u8; input.len()];
        unsafe {
            context.OMSetRenderTargets(None, None);
            context.CopyResource(&staging, &texture);
            let mut map = D3D11_MAPPED_SUBRESOURCE::default();
            context.Map(&staging, 0, D3D11_MAP_READ, 0, Some(&mut map))?;
            for (y, row) in data.chunks_exact_mut(w as usize * 4).enumerate() {
                let p = map.pData.cast::<u8>().add(y * map.RowPitch as usize);
                row.copy_from_slice(std::slice::from_raw_parts(p, row.len()));
            }
            context.Unmap(&staging, 0);
        }
        Ok(data)
    };
    reset();
    draw(left, 0.5, 1.);
    let clipped = read()?;
    let mut changed = 0;
    for (i, (pixel, source)) in clipped
        .chunks_exact(4)
        .zip(input.chunks_exact(4))
        .enumerate()
    {
        if i as u32 % w >= w / 2 {
            assert_eq!(pixel, source, "a clipped pixel changed");
        } else if pixel != source {
            changed += 1;
        }
    }
    assert!(changed > 1000, "the lens must alter the stripe pattern");
    reset();
    draw(left, 0.5, 0.5);
    for ((half, original), full) in read()?.iter().zip(&input).zip(&clipped) {
        assert!((2 * i32::from(*half) - i32::from(*original) - i32::from(*full)).abs() <= 3);
    }
    reset();
    draw(full[0], 1., 1.);
    let alone = read()?;
    reset();
    draw(left, 0.5, 1.);
    draw(full[0], 1., 1.);
    let layered = read()?;
    assert!(alone != input, "frosted draw had no effect");
    assert!(
        layered.iter().zip(&alone).filter(|(a, b)| a != b).count() > 100,
        "second lens failed to sample the previous one"
    );
    Ok(())
}
