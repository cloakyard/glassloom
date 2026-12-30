//! Exercise the production shader compiler, snapshot and draw calls on Windows
//! without a swap chain. A missing shader must fail here, never fall back.
#![cfg(all(target_os = "windows", feature = "windows-glass"))]

#[path = "../../../ports/windows/renderer/glass_d3d11.rs"]
mod glass_d3d11;
#[path = "../../../patches/glass_region.rs"]
mod glass_region;
#[path = "../../../ports/windows/renderer/glass_shader.rs"]
mod glass_shader;

use anyhow::{Context, Result};
use glass_d3d11::{Draw, GlassPass, Target};
use glass_region::Pass;
use windows::Win32::{
    Foundation::HMODULE,
    Graphics::{Direct3D::*, Direct3D11::*, Dxgi::Common::*},
};

// A cross-built test binary can travel with just its input images. Native
// CI and local cargo tests still resolve fixtures from this checkout.
fn fixture_root() -> std::path::PathBuf {
    std::env::var_os("GLASSLOOM_D3D_FIXTURES")
        .map(std::path::PathBuf::from)
        .unwrap_or_else(|| std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../.."))
}

// Explicit adapter tests never retry on WARP. Keeping separate entry points
// and output variables prevents a VM adapter run replacing software evidence.
fn output(driver: D3D_DRIVER_TYPE) -> Option<std::ffi::OsString> {
    std::env::var_os(if driver == D3D_DRIVER_TYPE_WARP {
        "GLASSLOOM_WARP_OUTPUT"
    } else {
        "GLASSLOOM_ADAPTER_OUTPUT"
    })
}

fn renderer(driver: D3D_DRIVER_TYPE) -> Result<(ID3D11Device, ID3D11DeviceContext)> {
    let mut device = None;
    let mut context = None;
    unsafe {
        D3D11CreateDevice(
            None,
            driver,
            HMODULE::default(),
            D3D11_CREATE_DEVICE_BGRA_SUPPORT,
            Some(&[D3D_FEATURE_LEVEL_10_1]),
            D3D11_SDK_VERSION,
            Some(&mut device),
            None,
            Some(&mut context),
        )?;
    }
    let device = device.context("D3D11 device")?;
    let context = context.context("Immediate context")?;
    use windows::{Win32::Graphics::Dxgi::IDXGIDevice, core::Interface};
    let dxgi = device.cast::<IDXGIDevice>()?;
    let desc = unsafe { dxgi.GetAdapter()?.GetDesc()? };
    let name = desc
        .Description
        .split(|c| *c == 0)
        .next()
        .unwrap_or_default();
    eprintln!(
        "D3D11 {} device {} ({:04x}:{:04x}), feature level {:#x}, {}",
        if driver == D3D_DRIVER_TYPE_WARP {
            "WARP"
        } else {
            "adapter"
        },
        String::from_utf16_lossy(name),
        desc.VendorId,
        desc.DeviceId,
        unsafe { device.GetFeatureLevel() }.0,
        std::env::consts::ARCH,
    );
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
    plan: std::cell::RefCell<glass_region::PlanCache>,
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
            plan: Default::default(),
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
        let draws = [Draw {
            viewport: clip,
            params: *params,
            opacity,
        }];
        let mut plan = self.plan.borrow_mut();
        for pass in glass_d3d11::prepare(&mut plan, [self.width, self.height], &draws) {
            self.draw_pass(&draws, pass).unwrap();
        }
    }
    fn draw_pass(&self, draws: &[Draw], pass: &Pass) -> Result<()> {
        self.pass.draw(
            self.context,
            Target {
                texture: &self.texture,
                view: &self.views,
                viewport: &self.viewport,
            },
            draws,
            pass,
        )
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
    reads_prior_paints_and_respects_clip_and_opacity(D3D_DRIVER_TYPE_WARP)
}

#[test]
#[ignore = "requires an explicit Direct3D adapter run"]
fn adapter_reads_prior_paints_and_respects_clip_and_opacity() -> Result<()> {
    reads_prior_paints_and_respects_clip_and_opacity(D3D_DRIVER_TYPE_HARDWARE)
}

fn reads_prior_paints_and_respects_clip_and_opacity(driver: D3D_DRIVER_TYPE) -> Result<()> {
    let (device, context) = renderer(driver)?;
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
    // Match the production sub-viewport. The shader samples the original
    // backdrop at every covered pixel, even outside the rounded corners.
    let bounds = |hw: f32, hh: f32| {
        let x = (w as f32 * 0.5 - hw).floor();
        let y = (h as f32 * 0.5 - hh).floor();
        D3D11_VIEWPORT {
            TopLeftX: x,
            TopLeftY: y,
            Width: w as f32 - 2. * x,
            Height: h as f32 - 2. * y,
            ..canvas.viewport[0]
        }
    };
    let face = bounds(68., 34.);
    let left = D3D11_VIEWPORT {
        Width: (w / 2) as f32 - face.TopLeftX,
        ..face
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
        let (x, y) = (i as u32 % w, i as u32 / w);
        if x >= w / 2
            || x < face.TopLeftX as u32
            || y < face.TopLeftY as u32
            || y >= h - face.TopLeftY as u32
        {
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
    draw(face, 1., 1., neutral);
    let alone = canvas.read()?;
    canvas.reset(&input);
    draw(left, 0.5, 1., neutral);
    draw(face, 1., 1., neutral);
    let layered = canvas.read()?;
    assert!(alone != input, "frosted draw had no effect");
    assert!(
        layered.iter().zip(&alone).filter(|(a, b)| a != b).count() > 100,
        "second lens failed to sample the previous one"
    );
    // Sample the independent group edge channels in the production
    // uniform. The center of the left circle must remain unchanged.
    let pair = |falloff, filtering, shadow, diffusion| -> Result<Vec<u8>> {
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
        params[20] = diffusion;
        params[25..28].copy_from_slice(&[falloff, filtering, shadow]);
        canvas.reset(&input);
        canvas.draw(bounds(58., 32.), &params, 1.);
        canvas.read()
    };
    let base = pair(0., 0., 0., 0.)?;
    let center = (h / 2 * w + w / 2 - 26) as usize * 4;
    for edited in [
        pair(1., 0., 0., 0.)?,
        pair(0., 1., 0., 0.)?,
        pair(0., 0., 0., 1.)?,
    ] {
        assert_ne!(base, edited, "group edge uniform had no effect");
        assert_eq!(base[center..center + 4], edited[center..center + 4]);
    }
    let shadow = pair(0., 0., 1., 0.)?;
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
fn warp_renders_swiftui_contrast_and_focus_fixtures() -> Result<()> {
    renders_swiftui_contrast_and_focus_fixtures(D3D_DRIVER_TYPE_WARP)
}

#[test]
#[ignore = "requires an explicit Direct3D adapter run"]
fn adapter_renders_swiftui_contrast_and_focus_fixtures() -> Result<()> {
    renders_swiftui_contrast_and_focus_fixtures(D3D_DRIVER_TYPE_HARDWARE)
}

fn renders_swiftui_contrast_and_focus_fixtures(driver: D3D_DRIVER_TYPE) -> Result<()> {
    use std::path::Path;

    let (device, context) = renderer(driver)?;
    let root = fixture_root().join("reference/fixtures/macos");
    let output = output(driver);
    for theme in ["light", "dark"] {
        let dark = theme == "dark";
        let standard = if dark {
            root.join("dark")
        } else {
            root.clone()
        };
        let high = root.join("contrast/increased").join(theme);
        for (state, chart) in [
            ("", "steps-backdrop"),
            ("increased", "steps-backdrop"),
            ("inactive", "backdrop"),
            ("", "backdrop"),
            ("", "backdrop-shifted"),
            ("increased", "backdrop"),
            ("increased", "backdrop-shifted"),
        ] {
            let inactive = state == "inactive";
            // Active color charts have paired SwiftUI and WebGPU crops for
            // Clear and Regular. Keep existing step and inactive paths stable.
            let paired = !inactive && chart != "steps-backdrop";
            if paired && output.is_none() {
                continue;
            }
            let folder = if state.is_empty() { &standard } else { &high };
            let backdrop = image::open(folder.join(format!("{chart}.png")))?.into_rgba8();
            let (width, height) = backdrop.dimensions();
            assert_eq!((width, height), (1400, 794));
            let canvas = Canvas::new(&device, &context, width, height)?;
            let mut bgra = backdrop.into_raw();
            for px in bgra.chunks_exact_mut(4) {
                px.swap(0, 2);
            }
            for (style, strength, frost, diffuse_frost) in [
                ("clear", 0., 0.45, 18.),
                ("regular", 0.5, 8., 12.),
                ("frosted", 1., 30., 32.),
            ] {
                if paired && style == "frosted" {
                    continue;
                }
                let mut params = [0.; 28];
                params[..12].copy_from_slice(&[
                    700.,
                    365.,
                    248.,
                    76.,
                    76.,
                    2.,
                    if inactive { 90. / (1. + strength) } else { 90. },
                    2. * if inactive { diffuse_frost } else { frost },
                    strength,
                    if dark { 1. } else { 0. },
                    if inactive { 1. } else { 0. },
                    if state.is_empty() { 0. } else { 1. },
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
                assert!(rgba != bgra, "{theme} {state} {style} did not render");
                for px in rgba.chunks_exact_mut(4) {
                    px.swap(0, 2);
                }
                if let Some(out) = &output {
                    let mut dir = Path::new(out).join(state).join(theme);
                    if paired {
                        dir.push(chart);
                    }
                    std::fs::create_dir_all(&dir)?;
                    let rendered = image::RgbaImage::from_raw(width, height, rgba)
                        .context("Invalid WARP readback")?;
                    image::imageops::crop_imm(&rendered, 428, 269, 544, 192)
                        .to_image()
                        .save(dir.join(format!("{style}-hlsl.png")))?;
                }
            }
        }
    }
    Ok(())
}

/// A vertical ramp encodes the sampled row. Compare the dispersion band
/// independently of the deeper fold, in both directions and at both scales.
/// Match scripts/glass_replay.py::check_pull_sheet in native D3D11.
#[test]
fn warp_refracts_pull_sheet_edges() -> Result<()> {
    let (device, context) = renderer(D3D_DRIVER_TYPE_WARP)?;
    for scale in [1u32, 2] {
        let (width, height) = (400 * scale, 128 * scale);
        let canvas = Canvas::new(&device, &context, width, height)?;
        let s = scale as f32;
        let mut params = [0.; 28];
        params[..7].copy_from_slice(&[200. * s, 64. * s, 200. * s, 56. * s, 48. * s, s, 25. * s]);
        params[14] = -s; // continuous corners
        params[15] = 1.;
        params[18] = -25. * s; // pull depth
        params[21..25].fill(1.);
        for sign in [1, -1] {
            let ramp = image::RgbaImage::from_fn(width, height, |_, y| {
                let level = (y * (2 / scale)) as u8;
                let v = if sign == 1 { level } else { 255 - level };
                image::Rgba([v, v, v, 255])
            });
            let mut draw = |dispersion: f32, contrast: f32| {
                params[11] = contrast;
                params[16] = dispersion * s;
                canvas.reset(ramp.as_raw());
                canvas.draw(canvas.viewport[0], &params, 1.);
                canvas.read()
            };
            let split = draw(20., 0.)?;
            let neutral = draw(0., 0.)?;
            assert_eq!(draw(20., 1.)?, draw(0., 1.)?);
            let index = |y: u32| ((y * width + width / 2) * 4) as usize;
            let bottom = 120 * scale;
            let outer = bottom - (scale + 1);
            let expected = if scale == 1 {
                [62, 44, 27]
            } else {
                [66, 45, 25]
            };
            for (row, rgb) in [(outer, expected), (bottom - 15 * scale, [8; 3])] {
                for (channel, target) in [2, 1, 0].into_iter().zip(rgb) {
                    let i = index(row) + channel; // BGRA
                    let delta = sign * (i32::from(ramp.as_raw()[i]) - i32::from(split[i]));
                    assert!(
                        (delta - target).abs() <= 2,
                        "{scale}x row {row} channel {channel}: {delta}"
                    );
                }
            }
            for y in 0..height {
                let i = index(y);
                assert_eq!(split[i + 1], neutral[i + 1]);
                if (50 * scale..90 * scale).contains(&y) {
                    assert_eq!(&split[i..i + 3], &ramp.as_raw()[i..i + 3]);
                }
            }
        }
    }
    Ok(())
}

/// Move a neutral field by one point per draw under the same 92 × 28 pt
/// button as the SwiftUI display recording. Reuse the pass across offsets
/// so a stale mip chain or snapshot is visible on the next readback.
#[test]
fn warp_tracks_moving_button_backdrops() -> Result<()> {
    tracks_moving_button_backdrops(D3D_DRIVER_TYPE_WARP)
}

#[test]
#[ignore = "requires an explicit Direct3D adapter run"]
fn adapter_tracks_moving_button_backdrops() -> Result<()> {
    tracks_moving_button_backdrops(D3D_DRIVER_TYPE_HARDWARE)
}

fn tracks_moving_button_backdrops(driver: D3D_DRIVER_TYPE) -> Result<()> {
    use image::imageops::{FilterType, crop_imm, replace, resize};
    use std::path::Path;

    let (device, context) = renderer(driver)?;
    let canvas = Canvas::new(&device, &context, 320, 160)?;
    let clip = D3D11_VIEWPORT {
        TopLeftX: 62.,
        TopLeftY: 50.,
        Width: 188.,
        Height: 60.,
        ..canvas.viewport[0]
    };
    let art = fixture_root().join("reference/groups");
    let output = output(driver);
    for (name, last) in [("stripes", 384), ("camera", 48), ("brick", 48)] {
        let src = image::open(art.join(format!("{name}.png")))?.into_luma8();
        let scene = resize(
            &src,
            2 * src.width(),
            2 * src.height(),
            FilterType::Triangle,
        );
        for (theme, strength) in [("light", 0.35), ("dark", 0.5)] {
            let mut params = [0.; 28];
            // Start at (384, 384) in the full image to preserve all four mip origins.
            let frost = 0.45 + (8. - 0.45) * (2. * strength);
            params[..10].copy_from_slice(&[
                156.,
                80.,
                92.,
                28.,
                28.,
                2.,
                90.,
                2. * frost,
                strength,
                if theme == "dark" { 1. } else { 0. },
            ]);
            params[15] = 1.; // one member
            params[19] = 2.; // standalone button
            params[21..25].fill(1.);
            let mut sheet = image::RgbImage::new(224 * 10, 80 * (last / 10 + 1));
            for offset in 0..=last {
                let region = crop_imm(&scene, 384 + offset * 2, 384, 320, 160).to_image();
                let bgra = image::DynamicImage::ImageLuma8(region).into_rgba8();
                canvas.reset(bgra.as_raw());
                canvas.draw(clip, &params, 1.);
                let mut rendered = canvas.read()?;
                assert!(
                    rendered.as_slice() != bgra.as_raw().as_slice(),
                    "{name} {offset}"
                );
                for pixel in rendered.chunks_exact_mut(4) {
                    pixel.swap(0, 2);
                }
                let rgba = image::RgbaImage::from_raw(320, 160, rendered)
                    .context("Invalid button readback")?;
                let tile =
                    image::DynamicImage::ImageRgba8(crop_imm(&rgba, 44, 40, 224, 80).to_image())
                        .into_rgb8();
                replace(
                    &mut sheet,
                    &tile,
                    i64::from(offset % 10 * 224),
                    i64::from(offset / 10 * 80),
                );
            }
            if let Some(out) = &output {
                let dir = Path::new(out).join("motion").join(theme);
                std::fs::create_dir_all(&dir)?;
                sheet.save(dir.join(format!("{name}.png")))?;
            }
        }
    }
    Ok(())
}

// Compare the production snapshot/cache path to one full drawable copy per
// draw. Both use the same shaders, viewports, blend weights and D3D11 device.
fn circle(x: f32, y: f32, scale: f32) -> Draw {
    let mut params = [0.; 28];
    let r = 24. * scale;
    params[..9].copy_from_slice(&[x, y, r, r, r, scale, 45. * scale, 8. * scale, 0.5]);
    params[14] = -1.;
    params[15] = 1.;
    params[21..25].fill(1.);
    let outer = r + scale.ceil();
    Draw {
        params,
        opacity: 1.,
        viewport: D3D11_VIEWPORT {
            TopLeftX: (x - outer).floor(),
            TopLeftY: (y - outer).floor(),
            Width: (x + outer).ceil() - (x - outer).floor(),
            Height: (y + outer).ceil() - (y - outer).floor(),
            MaxDepth: 1.,
            ..Default::default()
        },
    }
}

fn compare_draws(
    control: &Canvas,
    planned: &Canvas,
    input: &[u8],
    draws: &[Draw],
    trials: usize,
) -> Result<serde_json::Value> {
    let (w, h) = (control.width, control.height);
    let full: Vec<_> = (0..draws.len())
        .map(|i| Pass {
            copy: [0, 0, w, h],
            blit: [0, 0, w, h],
            mask: 1 << i,
            mip_levels: 5,
        })
        .collect();
    let mut previous: Vec<_> = glass_d3d11::plan([w, h], draws).collect();
    let mut cache = planned.plan.borrow_mut();
    let batches = glass_d3d11::prepare(&mut cache, [w, h], draws);
    assert_eq!(batches, previous.as_slice());
    for pass in &mut previous {
        pass.blit = pass.copy;
    }
    let pixels: u64 = batches
        .iter()
        .map(|p| u64::from(p.blit[2]) * u64::from(p.blit[3]))
        .sum();
    let texture_pixels: u64 = batches
        .iter()
        .map(|p| u64::from(p.copy[2]) * u64::from(p.copy[3]))
        .sum();
    let full_pixels = u64::from(w) * u64::from(h) * draws.len() as u64;
    assert!(pixels <= texture_pixels && texture_pixels <= full_pixels);
    let render = |canvas: &Canvas, passes: &[Pass]| -> Result<Vec<u8>> {
        canvas.reset(input);
        for pass in passes {
            canvas.draw_pass(draws, pass)?;
        }
        canvas.read()
    };
    let reference = render(control, &full)?;
    let actual = render(planned, batches)?;
    assert!(
        actual == render(control, &previous)?,
        "{w}x{h}: reduced blit changed pixels"
    );
    let mut max_error = 0;
    let mut sum = 0_u64;
    let mut visible = 0;
    for ((a, b), src) in reference
        .chunks_exact(4)
        .zip(actual.chunks_exact(4))
        .zip(input.chunks_exact(4))
    {
        if a != src {
            visible += 1;
        }
        assert_eq!(a[3], b[3]);
        for channel in 0..3 {
            let delta = a[channel].abs_diff(b[channel]);
            max_error = max_error.max(delta);
            sum += u64::from(delta);
        }
    }
    assert!(visible > 500);
    let mean_error = sum as f64 / (3 * visible) as f64;
    assert!(
        max_error <= 4 && mean_error < 0.1,
        "{w}x{h}: max={max_error} mean={mean_error}"
    );
    // Include upload, staging and readback in both wall clocks. Keep each
    // cache warm and reverse the order every pair. No timing gate on CI.
    let mut elapsed = [Vec::new(), Vec::new()];
    for trial in 0..trials {
        for index in [trial % 2, 1 - trial % 2] {
            let start = std::time::Instant::now();
            let result = if index == 0 {
                render(control, &full)?
            } else {
                render(planned, batches)?
            };
            elapsed[index].push(start.elapsed().as_micros() as u64);
            let expected = if index == 0 { &reference } else { &actual };
            assert!(&result == expected, "unstable D3D11 readback");
        }
    }
    Ok(serde_json::json!({
        "lenses":draws.len(), "copies":batches.len(), "full_pixels":full_pixels,
        "texture_pixels":texture_pixels,"copied_pixels":pixels, "max_error":max_error, "mean_error":mean_error,
        "full_us":elapsed[0], "planned_us":elapsed[1],
    }))
}

#[test]
fn warp_refreshes_reused_mips_after_clear_frames() -> Result<()> {
    refreshes_reused_mips_after_clear_frames(D3D_DRIVER_TYPE_WARP)
}

#[test]
#[ignore = "requires an explicit Direct3D adapter run"]
fn adapter_refreshes_reused_mips_after_clear_frames() -> Result<()> {
    refreshes_reused_mips_after_clear_frames(D3D_DRIVER_TYPE_HARDWARE)
}

fn refreshes_reused_mips_after_clear_frames(driver: D3D_DRIVER_TYPE) -> Result<()> {
    let (device, context) = renderer(driver)?;
    let (w, h) = (256, 192);
    let control = Canvas::new(&device, &context, w, h)?;
    let planned = Canvas::new(&device, &context, w, h)?;
    // All passes occupy the same cache entry. Change the pattern every frame
    // so sampling an old blurred image cannot reproduce the reference.
    let steps = [
        // Match the Metal replay at 2×. Only the button needs the
        // additional reflection levels at 10% strength.
        (0., 0.9, false, 1),
        (0., 0.9, true, 1),
        (0.1, 3.92, false, 3),
        (0.1, 3.92, true, 5),
        (0., 0.9, true, 1),
        (1., 60., true, 5),
        (0., 0.9, false, 1),
        (1., 60., false, 5),
    ];
    // Follow the refracting lenses with the same plate on either side
    // of full tint. Restore the blur after a zero-radius frame.
    let plates = [
        (0.9951, 27., 5),
        (1., 27., 1),
        (0.47, 0., 1),
        (0.47, 27., 5),
    ];
    let draws = steps
        .into_iter()
        .map(|(strength, frost, button, levels)| (strength, frost, Some(button), levels))
        .chain(plates.map(|(strength, frost, levels)| (strength, frost, None, levels)));
    for (frame, (strength, frost, button, levels)) in draws.enumerate() {
        let input: Vec<u8> = (0..w * h)
            .flat_map(|i| {
                let value = ((i % w + 3 * (i / w) + frame as u32 * 41) % 256) as u8;
                [value, 255 - value, value, 255]
            })
            .collect();
        let mut draw = circle(128.5, 96.25, 2.);
        draw.params[7] = frost;
        draw.params[8] = strength;
        if let Some(button) = button {
            draw.params[19] = if button { 2. } else { 0. };
        } else {
            draw.params[6] = 0.;
            draw.params[12] = 0.87;
            draw.params[14] = 0.;
            draw.params[15] = 0.;
        }
        let pass = glass_d3d11::plan([w, h], &[draw]).next().unwrap();
        if button.is_some() {
            assert_eq!(pass.copy, [0, 0, w, h]);
        } else if levels == 1 {
            assert_eq!(pass.blit, [76, 43, 105, 106]);
            let pair = [55.5, 200.5].map(|x| {
                let mut plate = circle(x, 96.25, 2.);
                plate.params = draw.params;
                plate.params[0] = x;
                plate
            });
            assert_eq!(glass_d3d11::plan([w, h], &pair).count(), 1);
            let result = compare_draws(&control, &planned, &input, &pair, 0)?;
            assert_eq!(result["max_error"], 0);
        }
        assert_eq!(pass.mip_levels, levels);
        let result = compare_draws(&control, &planned, &input, &[draw], 0)?;
        assert_eq!(result["max_error"], 0);
    }
    Ok(())
}

#[test]
fn warp_matches_ordered_full_snapshots() -> Result<()> {
    matches_ordered_full_snapshots(D3D_DRIVER_TYPE_WARP)
}

#[test]
#[ignore = "requires an explicit Direct3D adapter run"]
fn adapter_matches_ordered_full_snapshots() -> Result<()> {
    matches_ordered_full_snapshots(D3D_DRIVER_TYPE_HARDWARE)
}

fn matches_ordered_full_snapshots(driver: D3D_DRIVER_TYPE) -> Result<()> {
    let (device, context) = renderer(driver)?;
    let mut report = std::collections::BTreeMap::new();
    for (w, h, scale) in [
        (960, 540, 1.),
        (1920, 1080, 2.),
        (3840, 2160, 2.),
        (960, 720, 1.5),
        (959, 719, 1.5),
    ] {
        let control = Canvas::new(&device, &context, w, h)?;
        let planned = Canvas::new(&device, &context, w, h)?;
        // Different patterns in x and y expose an incorrect texture origin.
        let input: Vec<u8> = (0..w * h)
            .flat_map(|i| {
                let (x, y) = (i % w, i / w);
                [
                    (x * 3 + y) as u8,
                    (y * 5) as u8,
                    if (x + 2 * y) / 15 % 2 == 0 { 230 } else { 18 },
                    255,
                ]
            })
            .collect();
        if (w, h) == (1920, 1080) || (w, h) == (959, 719) {
            let draws = [
                (w as f32 / 2. + 0.5, h as f32 / 2. + 0.25),
                (w as f32 - 32.5, h as f32 - 24.25),
            ]
            .map(|(x, y)| {
                let mut draw = circle(x, y, scale);
                draw.params[7] = 0.45 * scale;
                draw.params[8] = 0.;
                draw
            });
            assert!(glass_d3d11::plan([w, h], &draws).all(|pass| pass.mip_levels == 1));
            let row = compare_draws(&control, &planned, &input, &draws, 2)?;
            assert!(
                row["copied_pixels"].as_u64().unwrap() * 5 < row["full_pixels"].as_u64().unwrap()
            );
            report.insert(format!("{w}x{h}-clear"), row);
        }
        if scale == 1.5 {
            let mut clipped = circle(351.5, 271.25, scale);
            clipped.viewport.Width *= 0.65;
            clipped.opacity = 0.5;
            let mut button = circle(373.5, 285., scale);
            button.params[19] = 2.;
            let mut group = circle(390., 244., scale);
            group.params[2] = 78.;
            group.params[13..16].copy_from_slice(&[42., 48., 2.]);
            group.params[27] = 1.;
            group.viewport.TopLeftX = 297.;
            group.viewport.TopLeftY = 193.;
            group.viewport.Width = 186.;
            group.viewport.Height = 102.;
            let mut thumb = circle(335., 288.5, scale);
            thumb.params[6] = -7.875;
            let mut stack = [clipped, group, button, thumb];
            for order in ["forward", "reverse"] {
                let row = compare_draws(&control, &planned, &input, &stack, 0)?;
                assert_eq!(row["copies"], 4);
                report.insert(format!("{w}x{h}-{order}"), row);
                stack.reverse();
            }
            continue;
        }
        for count in [1, 8, 24] {
            let cols = count.min(8);
            let rows = count / cols;
            let lenses: Vec<_> = (0..count)
                .map(|i| {
                    circle(
                        w as f32 / 2. + ((i % cols) as f32 - (cols - 1) as f32 / 2.) * 56. * scale,
                        h as f32 / 2. + ((i / cols) as f32 - (rows - 1) as f32 / 2.) * 84. * scale,
                        scale,
                    )
                })
                .collect();
            let row = compare_draws(&control, &planned, &input, &lenses, 6)?;
            assert_eq!(row["copies"], cols);
            assert!(
                row["copied_pixels"].as_u64().unwrap() * 5 < row["full_pixels"].as_u64().unwrap()
            );
            report.insert(format!("{w}x{h}-{count}"), row);
        }
    }
    if let Some(path) = output(driver) {
        let root = std::path::PathBuf::from(path);
        std::fs::create_dir_all(&root)?;
        std::fs::write(
            root.join("snapshots.json"),
            serde_json::to_string_pretty(&report)? + "\n",
        )?;
    }
    Ok(())
}

// Reuse textures across unlike frames. Compare against fully initialized
// snapshots on a separate canvas so the baseline cannot mask a stale read.
fn check_changing_frames(driver: D3D_DRIVER_TYPE) -> Result<()> {
    let (device, context) = renderer(driver)?;
    for (w, h) in [(640, 480), (641, 479)] {
        let planned = Canvas::new(&device, &context, w, h)?;
        let baseline = Canvas::new(&device, &context, w, h)?;
        let mut cache = planned.plan.borrow_mut();
        for frame in 0..24u32 {
            let input: Vec<_> = (0..w * h)
                .flat_map(|i| {
                    let x = (i % w + 31 * frame) as u8;
                    let y = (i / w + 53 * frame) as u8;
                    [x, y, x ^ y, 255]
                })
                .collect();
            let offset = ((frame / 2) % 4) as f32 * 31.25;
            let mut draws = [
                circle(183.5 + offset, 150., 1.5),
                circle(221., 166., 1.5),
                circle(w as f32 - 30., h as f32 - 32., 1.5),
            ];
            if frame % 2 == 1 {
                draws[1].viewport.Width *= 0.6;
                draws[1].opacity = 0.4;
            }
            if (frame / 4) % 2 == 1 {
                draws[2].params[7] = 0.675;
                draws[2].params[8] = 0.;
            }
            if frame >= 16 {
                let mut thin = circle(199.5, 99.55, 1.);
                thin.params[2..5].copy_from_slice(&[60., 12., 13.]);
                thin.params[7] = 0.;
                if frame >= 20 {
                    thin.params[4] = 12.;
                    thin.params[18] = -10.;
                    thin.params[16] = 12.;
                }
                thin.viewport = D3D11_VIEWPORT {
                    TopLeftX: 139.,
                    TopLeftY: 87.,
                    Width: 121.,
                    Height: 25.,
                    ..thin.viewport
                };
                draws[0] = thin;
            }
            let batches = glass_d3d11::prepare(&mut cache, [w, h], &draws);
            let fresh: Vec<_> = glass_d3d11::plan([w, h], &draws).collect();
            assert_eq!(batches, fresh.as_slice());
            planned.reset(&input);
            for pass in batches {
                planned.draw_pass(&draws, pass)?;
            }
            let actual = planned.read()?;
            baseline.reset(&input);
            for mut pass in fresh {
                pass.blit = pass.copy;
                baseline.draw_pass(&draws, &pass)?;
            }
            let expected = baseline.read()?;
            assert!(
                actual != input && actual == expected,
                "{w}x{h} frame {frame}"
            );
        }
    }
    Ok(())
}

#[test]
fn warp_refreshes_cached_plans() -> Result<()> {
    check_changing_frames(D3D_DRIVER_TYPE_WARP)
}

#[test]
#[ignore = "requires a Direct3D adapter"]
fn adapter_refreshes_cached_plans() -> Result<()> {
    check_changing_frames(D3D_DRIVER_TYPE_HARDWARE)
}

#[test]
fn compare_plan_costs() -> Result<()> {
    use std::hint::black_box;
    const ITERATIONS: u32 = 4096;
    let mut report = std::collections::BTreeMap::new();
    let size = [1920, 1080];
    for count in [1, 8, 24] {
        let base: Vec<_> = (0..count)
            .map(|i| {
                circle(
                    540. + (i % 8) as f32 * 112.,
                    372. + (i / 8) as f32 * 168.,
                    2.,
                )
            })
            .collect();
        for (name, moving) in [("fixed", 0), ("one", 1), ("all", count)] {
            if name == "all" && count == 1 {
                continue;
            }
            let mut shifted = base.clone();
            for draw in &mut shifted[..moving] {
                draw.params[0] += 0.25;
            }
            let frames = [base.as_slice(), shifted.as_slice()];
            let mut cache = glass_region::PlanCache::default();
            for draws in frames.into_iter().cycle().take(6) {
                let expected: Vec<_> = glass_d3d11::plan(size, draws).collect();
                assert_eq!(glass_d3d11::prepare(&mut cache, size, draws), expected);
            }
            // Alternate first mover. Consume each pass identically without
            // collecting the old iterator into a heap-allocated vector.
            let mut ns = [Vec::new(), Vec::new()];
            for trial in 0..12 {
                for mode in [trial % 2, 1 - trial % 2] {
                    let start = std::time::Instant::now();
                    for i in 0..ITERATIONS {
                        let draws = black_box(frames[i as usize % 2]);
                        if mode == 0 {
                            for pass in glass_d3d11::plan(size, draws) {
                                black_box(&pass);
                            }
                        } else {
                            for pass in glass_d3d11::prepare(&mut cache, size, draws) {
                                black_box(pass);
                            }
                        }
                    }
                    ns[mode].push(start.elapsed().as_nanos() as u64 / u64::from(ITERATIONS));
                }
            }
            report.insert(
                format!("{count}-{name}"),
                serde_json::json!({"iterations":ITERATIONS,"fresh_ns":ns[0],"cached_ns":ns[1]}),
            );
        }
    }
    if let Some(root) = output(D3D_DRIVER_TYPE_WARP) {
        let root = std::path::PathBuf::from(root);
        std::fs::create_dir_all(&root)?;
        std::fs::write(
            root.join("plan.json"),
            serde_json::to_string_pretty(&report)? + "\n",
        )?;
    }
    Ok(())
}
