//! Exercise the production shader compiler, snapshot and draw calls on Windows
//! without a swap chain. A missing shader must fail here, never fall back.
#![cfg(all(target_os = "windows", feature = "windows-glass"))]

#[path = "../../../ports/windows/renderer/glass_d3d11.rs"]
mod glass_d3d11;
#[path = "../../../ports/windows/renderer/glass_shader.rs"]
mod glass_shader;

use anyhow::{Context, Result};
use glass_d3d11::{GlassPass, Target};
use windows::Win32::{
    Foundation::HMODULE,
    Graphics::{Direct3D::*, Direct3D11::*, Dxgi::Common::*},
};

fn warp() -> Result<(ID3D11Device, ID3D11DeviceContext)> {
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
    Ok((device, context))
}

struct Canvas<'a> {
    context: &'a ID3D11DeviceContext,
    texture: ID3D11Texture2D,
    staging: ID3D11Texture2D,
    views: [Option<ID3D11RenderTargetView>; 1],
    pass: GlassPass,
    viewport: [D3D11_VIEWPORT; 1],
    width: u32,
    height: u32,
}

impl<'a> Canvas<'a> {
    fn new(
        device: &ID3D11Device,
        context: &'a ID3D11DeviceContext,
        w: u32,
        h: u32,
    ) -> Result<Self> {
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
        let pass = GlassPass::new(device, &texture, glass_shader::bytecode()?)?;
        let viewport = [D3D11_VIEWPORT {
            Width: w as f32,
            Height: h as f32,
            MaxDepth: 1.,
            ..Default::default()
        }];

        Ok(Self {
            context,
            texture,
            staging,
            views,
            pass,
            viewport,
            width: w,
            height: h,
        })
    }
    fn reset(&self, bgra: &[u8]) {
        assert_eq!(bgra.len(), (self.width * self.height * 4) as usize);
        unsafe {
            self.context.OMSetRenderTargets(None, None);
            self.context.UpdateSubresource(
                &self.texture,
                0,
                None,
                bgra.as_ptr().cast(),
                self.width * 4,
                0,
            );
            self.context.OMSetRenderTargets(Some(&self.views), None);
        }
    }
    fn draw(&self, clip: D3D11_VIEWPORT, params: &[f32; 28], opacity: f32) {
        self.pass.draw(
            self.context,
            Target {
                texture: &self.texture,
                view: &self.views,
                viewport: &self.viewport,
            },
            clip,
            params,
            opacity,
        );
    }
    fn read(&self) -> Result<Vec<u8>> {
        let row_size = self.width as usize * 4;
        let mut data = vec![0; row_size * self.height as usize];
        unsafe {
            self.context.OMSetRenderTargets(None, None);
            self.context.CopyResource(&self.staging, &self.texture);
            let mut map = D3D11_MAPPED_SUBRESOURCE::default();
            self.context
                .Map(&self.staging, 0, D3D11_MAP_READ, 0, Some(&mut map))?;
            for (y, row) in data.chunks_exact_mut(row_size).enumerate() {
                let p = map.pData.cast::<u8>().add(y * map.RowPitch as usize);
                row.copy_from_slice(std::slice::from_raw_parts(p, row.len()));
            }
            self.context.Unmap(&self.staging, 0);
        }
        Ok(data)
    }
}

#[test]
fn glass_bytecode_is_shared_across_passes() -> Result<()> {
    let (vs, ps) = glass_shader::bytecode()?;
    let (next_vs, next_ps) = glass_shader::bytecode()?;
    assert!(vs.starts_with(b"DXBC") && ps.starts_with(b"DXBC"));
    assert_ne!(vs, ps);
    assert!(std::ptr::eq(vs, next_vs) && std::ptr::eq(ps, next_ps));
    Ok(())
}

#[test]
fn warp_reads_prior_paints_and_respects_clip_and_opacity() -> Result<()> {
    let (device, context) = warp()?;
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
    let canvas = Canvas::new(device, context, w, h)?;
    let left = D3D11_VIEWPORT {
        Width: (w / 2) as f32,
        ..canvas.viewport[0]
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

    let draw = |clip, strength: f32, opacity, finish: [f32; 4]| {
        let mut params = [0.; 28];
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
        params[21..25].copy_from_slice(&finish);
        canvas.draw(clip, &params, opacity);
    };
    let neutral = [1.; 4];
    canvas.reset(&input);
    draw(left, 0.5, 1., neutral);
    let clipped = canvas.read()?;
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
    // Confirm that WARP reads the saturation channel and
    // applies it to the face without desaturating the clipped half.
    canvas.reset(&input);
    draw(left, 0.5, 1., [1., 1., 1., 0.]);
    let gray = canvas.read()?;
    let inside = (h / 2 * w + w / 2 - 4) as usize * 4;
    assert_eq!(gray[inside], gray[inside + 1]);
    assert_eq!(gray[inside], gray[inside + 2]);
    assert_ne!(gray[inside..inside + 3], clipped[inside..inside + 3]);
    let outside = inside + 8 * 4;
    assert_eq!(gray[outside..outside + 4], input[outside..outside + 4]);

    canvas.reset(&input);
    draw(left, 0.5, 0.5, neutral);
    for ((half, original), full) in canvas.read()?.iter().zip(&input).zip(&clipped) {
        assert!((2 * i32::from(*half) - i32::from(*original) - i32::from(*full)).abs() <= 3);
    }
    canvas.reset(&input);
    draw(canvas.viewport[0], 1., 1., neutral);
    let alone = canvas.read()?;
    canvas.reset(&input);
    draw(left, 0.5, 1., neutral);
    draw(canvas.viewport[0], 1., 1., neutral);
    let layered = canvas.read()?;
    assert!(alone != input, "frosted draw had no effect");
    assert!(
        layered.iter().zip(&alone).filter(|(a, b)| a != b).count() > 100,
        "second lens failed to sample the previous one"
    );
    // Sample the independent group edge channels in the production
    // uniform. The center of the left circle must remain unchanged.
    let pair = |falloff, filtering, shadow| -> Result<Vec<u8>> {
        let mut params = [0.; 28];
        params[..9].copy_from_slice(&[
            w as f32 / 2.,
            h as f32 / 2.,
            48.,
            22.,
            22.,
            1.,
            45.,
            8.,
            0.5,
        ]);
        params[13..16].copy_from_slice(&[26., 32., 2.]);
        params[21..25].copy_from_slice(&neutral);
        params[25..28].copy_from_slice(&[falloff, filtering, shadow]);
        canvas.reset(&input);
        canvas.draw(canvas.viewport[0], &params, 1.);
        canvas.read()
    };
    let base = pair(0., 0., 0.)?;
    let center = (h / 2 * w + w / 2 - 26) as usize * 4;
    for edited in [pair(1., 0., 0.)?, pair(0., 1., 0.)?] {
        assert_ne!(base, edited, "group edge uniform had no effect");
        assert_eq!(base[center..center + 4], edited[center..center + 4]);
    }
    let shadow = pair(0., 0., 1.)?;
    // The shadow reaches below the circle without darkening its face or top.
    let below = center + w as usize * 4 * 25;
    let above = center - w as usize * 4 * 25;
    assert_eq!(base[above..above + 4], shadow[above..above + 4]);
    assert_eq!(base[center..center + 4], shadow[center..center + 4]);
    assert!((below..below + 3).any(|i| shadow[i] < base[i]));
    assert_eq!(shadow[below + 3], 255);
    Ok(())
}

/// Render the same full backdrop and 2× lens used by the Metal and SwiftUI study.
/// Saving the crop is optional. Every run checks that Clear, Regular and Frosted draw.
#[test]
fn warp_renders_the_six_swiftui_tonal_fixtures() -> Result<()> {
    use std::path::Path;

    let (device, context) = warp()?;
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../evidence/macos");
    let output = std::env::var_os("GLASSLOOM_WARP_OUTPUT");
    for theme in ["light", "dark"] {
        let dark = theme == "dark";
        let path = if dark {
            root.join("dark")
        } else {
            root.clone()
        };
        let backdrop = image::open(path.join("steps-backdrop.png"))?.into_rgba8();
        let (width, height) = backdrop.dimensions();
        assert_eq!((width, height), (1400, 794));
        let canvas = Canvas::new(&device, &context, width, height)?;
        let mut bgra = backdrop.into_raw();
        for px in bgra.chunks_exact_mut(4) {
            px.swap(0, 2);
        }
        for (style, strength, frost) in [
            ("clear", 0., 0.45),
            ("regular", 0.5, 8.),
            ("frosted", 1., 30.),
        ] {
            let mut params = [0.; 28];
            params[..10].copy_from_slice(&[
                700.,
                365.,
                248.,
                76.,
                76.,
                2.,
                90.,
                frost * 2.,
                strength,
                if dark { 1. } else { 0. },
            ]);
            params[15] = 1.;
            params[21..25].fill(1.);
            canvas.reset(&bgra);
            let clip = D3D11_VIEWPORT {
                TopLeftX: 452.,
                TopLeftY: 289.,
                Width: 496.,
                Height: 152.,
                ..canvas.viewport[0]
            };
            canvas.draw(clip, &params, 1.);
            let mut rgba = canvas.read()?;
            assert!(rgba != bgra, "{theme} {style} did not render");
            for px in rgba.chunks_exact_mut(4) {
                px.swap(0, 2);
            }
            if let Some(out) = &output {
                let dir = Path::new(out).join(theme);
                std::fs::create_dir_all(&dir)?;
                let rendered = image::RgbaImage::from_raw(width, height, rgba)
                    .context("Invalid WARP readback")?;
                image::imageops::crop_imm(&rendered, 428, 269, 544, 192)
                    .to_image()
                    .save(dir.join(format!("{style}-hlsl.png")))?;
            }
        }
    }
    Ok(())
}
