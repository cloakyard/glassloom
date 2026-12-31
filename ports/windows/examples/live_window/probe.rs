#[path = "../../renderer/glass_d3d11.rs"]
mod glass_d3d11;
#[path = "../../../../patches/glass_region.rs"]
mod glass_region;
#[path = "../../renderer/glass_shader.rs"]
mod glass_shader;

#[path = "fractional.rs"]
mod fractional;
#[path = "stress.rs"]
mod stress;

use anyhow::{Context, Result, ensure};
use glass_d3d11::{Draw, GlassPass, Target};
use serde_json::{Value, json};
use std::{fs, path::Path};
use windows::{
    Win32::{
        Foundation::{HMODULE, HWND, LPARAM, LRESULT, POINT, RECT, S_OK, WPARAM},
        Graphics::{
            Direct3D::*,
            Direct3D11::*,
            Dwm::DwmFlush,
            Dxgi::{Common::*, *},
            Gdi::*,
        },
        System::LibraryLoader::GetModuleHandleW,
        UI::{HiDpi::*, WindowsAndMessaging::*},
    },
    core::{Interface, w},
};

unsafe extern "system" fn window_proc(hwnd: HWND, msg: u32, w: WPARAM, l: LPARAM) -> LRESULT {
    unsafe { DefWindowProcW(hwnd, msg, w, l) }
}

// A top-down BGRA DIB allows a single compositor read per checkpoint.
// Restore the stock bitmap before deleting ours, including on early return.
#[derive(Default)]
struct DesktopRead {
    screen: HDC,
    memory: HDC,
    bitmap: HBITMAP,
    old: HGDIOBJ,
}

impl Drop for DesktopRead {
    fn drop(&mut self) {
        unsafe {
            if !self.old.is_invalid() {
                SelectObject(self.memory, self.old);
            }
            if !self.memory.is_invalid() {
                let _ = DeleteDC(self.memory);
            }
            if !self.bitmap.is_invalid() {
                let _ = DeleteObject(self.bitmap.into());
            }
            if !self.screen.is_invalid() {
                ReleaseDC(None, self.screen);
            }
        }
    }
}

struct Window(HWND);

impl Drop for Window {
    fn drop(&mut self) {
        unsafe {
            let _ = DestroyWindow(self.0);
        }
    }
}

impl Window {
    fn new() -> Result<Self> {
        unsafe {
            SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)?;
            let class = WNDCLASSW {
                lpfnWndProc: Some(window_proc),
                hInstance: GetModuleHandleW(None)?.into(),
                lpszClassName: w!("GlassloomLiveWindow"),
                ..Default::default()
            };
            ensure!(RegisterClassW(&class) != 0, "RegisterClassW failed");
            Ok(Self(CreateWindowExW(
                Default::default(),
                class.lpszClassName,
                w!("Glassloom · Direct3D 11"),
                WS_OVERLAPPEDWINDOW | WS_VISIBLE,
                72,
                72,
                480,
                320,
                None,
                None,
                Some(class.hInstance),
                None,
            )?))
        }
    }

    fn resize(&self, [w, h]: [u32; 2]) -> Result<()> {
        let mut frame = RECT {
            right: w as i32,
            bottom: h as i32,
            ..Default::default()
        };
        unsafe {
            AdjustWindowRectExForDpi(
                &mut frame,
                WS_OVERLAPPEDWINDOW,
                false,
                Default::default(),
                GetDpiForWindow(self.0),
            )?;
            SetWindowPos(
                self.0,
                None,
                0,
                0,
                frame.right - frame.left,
                frame.bottom - frame.top,
                SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE,
            )?;
            self.pump()?;
            GetClientRect(self.0, &mut frame)?;
            ensure!(
                frame.right == w as i32 && frame.bottom == h as i32,
                "Unexpected client area {frame:?}"
            );
        }
        Ok(())
    }

    fn pump(&self) -> Result<()> {
        unsafe {
            let mut msg = MSG::default();
            for _ in 0..256 {
                if !PeekMessageW(&mut msg, None, 0, 0, PM_REMOVE).as_bool() {
                    break;
                }
                let _ = TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }
            ensure!(IsWindowVisible(self.0).as_bool(), "Window closed");
        }
        Ok(())
    }

    // Compare only points belonging to this window. Never save desktop pixels.
    // A locked desktop or obscured client is distinct from a failed Present.
    fn observe(&self, size: [u32; 2], bgra: &[u8], lens_strip: bool) -> Result<Value> {
        // Do not redraw or replace the first backbuffer. DWM can still expose
        // the old size on the first read, so retain each observation in order.
        let mut attempts = Vec::new();
        for retries in 0..=4 {
            let mut sample = self.sample(size, bgra, lens_strip)?;
            attempts.push(sample.clone());
            if sample["verified"] == true || retries == 4 {
                sample["retries"] = json!(retries);
                sample["attempts"] = json!(attempts);
                return Ok(sample);
            }
        }
        unreachable!()
    }

    fn sample(&self, [w, h]: [u32; 2], bgra: &[u8], lens_strip: bool) -> Result<Value> {
        ensure!(
            bgra.len() == w as usize * h as usize * 4,
            "Invalid client buffer size"
        );
        self.pump()?;
        let mut origin = POINT::default();
        let (mut samples, mut matched, mut peak) = (0, 0, 0);
        unsafe {
            eprintln!("  Waiting for DWM");
            DwmFlush()?;
            eprintln!("  Sampling visible points");
            ClientToScreen(self.0, &mut origin).ok()?;
            let mut capture = DesktopRead {
                screen: GetDC(None),
                ..Default::default()
            };
            ensure!(
                !capture.screen.is_invalid(),
                "Cannot access the signed-in desktop"
            );
            capture.memory = CreateCompatibleDC(Some(capture.screen));
            ensure!(!capture.memory.is_invalid(), "CreateCompatibleDC failed");
            let mut data = std::ptr::null_mut();
            let info = BITMAPINFO {
                bmiHeader: BITMAPINFOHEADER {
                    biSize: std::mem::size_of::<BITMAPINFOHEADER>() as u32,
                    biWidth: w as i32,
                    biHeight: -(h as i32),
                    biPlanes: 1,
                    biBitCount: 32,
                    biCompression: BI_RGB.0,
                    ..Default::default()
                },
                ..Default::default()
            };
            capture.bitmap = CreateDIBSection(
                Some(capture.screen),
                &info,
                DIB_RGB_COLORS,
                &mut data,
                None,
                0,
            )?;
            ensure!(!data.is_null(), "No desktop readback memory");
            capture.old = SelectObject(capture.memory, capture.bitmap.into());
            ensure!(!capture.old.is_invalid(), "SelectObject failed");
            let mut visible = Vec::with_capacity(45);
            for i in 1..=9 {
                for j in 1..=5 {
                    let (x, y) = (w * i / 10, h * j / 6);
                    let p = POINT {
                        x: origin.x + x as i32,
                        y: origin.y + y as i32,
                    };
                    if WindowFromPoint(p) == self.0 {
                        visible.push((p, ((x + y * w) * 4) as usize));
                    }
                }
            }
            BitBlt(
                capture.memory,
                0,
                0,
                w as i32,
                h as i32,
                Some(capture.screen),
                origin.x,
                origin.y,
                SRCCOPY,
            )?;
            GdiFlush().ok()?;
            // A 32-bit scanline is naturally DWORD aligned. The DIB owns the
            // pixels until capture is dropped. Exclude occluded points both
            // before and after the copy, and ignore the unused fourth byte.
            for (p, off) in visible {
                if WindowFromPoint(p) != self.0 {
                    continue;
                }
                let err = (0..3)
                    .map(|c| bgra[off + c].abs_diff(*data.cast::<u8>().add(off + c)))
                    .max()
                    .unwrap();
                peak = peak.max(err);
                samples += 1;
                matched += i32::from(err <= 2);
            }
            // The sparse grid may miss the entire moving rim. Confirm client
            // coverage first, then compare the full 104 px strip through the
            // lenses. DWM can round the window corners outside the strip.
            if lens_strip && matched == 45 {
                ensure!([w, h] == [520, 352], "Unexpected lens dimensions");
                let strip = 120 * 520 * 4..224 * 520 * 4;
                let screen = std::slice::from_raw_parts(data.cast::<u8>(), bgra.len());
                peak = peak.max(
                    screen[strip.clone()]
                        .chunks_exact(4)
                        .zip(bgra[strip].chunks_exact(4))
                        .map(|(a, b)| (0..3).map(|c| a[c].abs_diff(b[c])).max().unwrap())
                        .max()
                        .unwrap(),
                );
            }
        }
        eprintln!("  {matched}/{samples} desktop points matched, peak error {peak}");
        Ok(
            json!({"sampled":samples,"withinTwo":matched,"maxError":peak,"verified":matched==45 && peak<=2}),
        )
    }
}

struct Renderer {
    device: ID3D11Device,
    context: ID3D11DeviceContext,
    chain: IDXGISwapChain1,
    adapter: String,
}

fn new_device(driver: D3D_DRIVER_TYPE) -> Result<(ID3D11Device, ID3D11DeviceContext)> {
    let (mut device, mut context) = (None, None);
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
        let device = device.context("D3D11 device")?;
        let context = context.context("D3D11 context")?;
        Ok((device, context))
    }
}

impl Renderer {
    fn new(window: &Window, driver: D3D_DRIVER_TYPE) -> Result<Self> {
        let (device, context) = new_device(driver)?;
        unsafe {
            let gpu = device.cast::<IDXGIDevice>()?.GetAdapter()?;
            let desc = gpu.GetDesc()?;
            let adapter =
                String::from_utf16_lossy(desc.Description.split(|v| *v == 0).next().unwrap());
            let factory: IDXGIFactory2 = gpu.GetParent()?;
            // Match GPUI's HWND path. A separate device is created for WARP.
            let chain = factory.CreateSwapChainForHwnd(
                &device,
                window.0,
                &DXGI_SWAP_CHAIN_DESC1 {
                    Format: DXGI_FORMAT_B8G8R8A8_UNORM,
                    SampleDesc: DXGI_SAMPLE_DESC {
                        Count: 1,
                        Quality: 0,
                    },
                    BufferUsage: DXGI_USAGE_RENDER_TARGET_OUTPUT,
                    BufferCount: 3,
                    Scaling: DXGI_SCALING_NONE,
                    SwapEffect: DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL,
                    AlphaMode: DXGI_ALPHA_MODE_IGNORE,
                    ..Default::default()
                },
                None,
                None,
            )?;
            Ok(Self {
                device,
                context,
                chain,
                adapter,
            })
        }
    }

    fn target(&self, [w, h]: [u32; 2]) -> Result<Frame<'_>> {
        unsafe {
            self.context.ClearState();
            self.context.Flush();
            eprintln!("  ResizeBuffers");
            self.chain
                .ResizeBuffers(0, w, h, DXGI_FORMAT_UNKNOWN, DXGI_SWAP_CHAIN_FLAG(0))?;
            eprintln!("  Preparing backbuffer");
            let texture: ID3D11Texture2D = self.chain.GetBuffer(0)?;
            let mut desc = D3D11_TEXTURE2D_DESC::default();
            texture.GetDesc(&mut desc);
            ensure!(
                [desc.Width, desc.Height] == [w, h],
                "Stale swap chain extent"
            );
            let (mut view, mut staging, mut raster) = (None, None, None);
            self.device
                .CreateRenderTargetView(&texture, None, Some(&mut view))?;
            self.device.CreateTexture2D(
                &D3D11_TEXTURE2D_DESC {
                    Usage: D3D11_USAGE_STAGING,
                    BindFlags: 0,
                    MiscFlags: 0,
                    CPUAccessFlags: D3D11_CPU_ACCESS_READ.0 as u32,
                    ..desc
                },
                None,
                Some(&mut staging),
            )?;
            self.device.CreateRasterizerState(
                &D3D11_RASTERIZER_DESC {
                    FillMode: D3D11_FILL_SOLID,
                    CullMode: D3D11_CULL_NONE,
                    DepthClipEnable: true.into(),
                    ..Default::default()
                },
                Some(&mut raster),
            )?;
            self.context.RSSetState(raster.as_ref());
            let pass = GlassPass::new(&self.device, &texture, glass_shader::bytecode()?)?;
            Ok(Frame {
                renderer: self,
                texture,
                view: [view],
                staging: staging.context("readback")?,
                pass,
                plan: Default::default(),
                size: [w, h],
                viewport: D3D11_VIEWPORT {
                    Width: w as f32,
                    Height: h as f32,
                    MaxDepth: 1.,
                    ..Default::default()
                },
            })
        }
    }

    fn shutdown(self) {
        unsafe {
            self.context.ClearState();
            drop(self.chain);
            self.context.Flush();
        }
    }
}

struct Frame<'a> {
    renderer: &'a Renderer,
    size: [u32; 2],
    texture: ID3D11Texture2D,
    view: [Option<ID3D11RenderTargetView>; 1],
    staging: ID3D11Texture2D,
    viewport: D3D11_VIEWPORT,
    pass: GlassPass,
    plan: std::cell::RefCell<glass_region::PlanCache>,
}

impl Frame<'_> {
    fn present(&self, label: &str, source: &[u8], draws: &[Draw]) -> Result<Vec<u8>> {
        let [w, h] = self.size;
        eprintln!("  {label} draw");
        let ctx = &self.renderer.context;
        ensure!(source.len() == (w * h * 4) as usize);
        unsafe {
            ctx.UpdateSubresource(&self.texture, 0, None, source.as_ptr().cast(), w * 4, 0);
        }
        let mut plan = self.plan.borrow_mut();
        for pass in glass_d3d11::prepare(&mut plan, self.size, draws) {
            self.pass.draw(
                ctx,
                Target {
                    texture: &self.texture,
                    view: &self.view,
                    viewport: &[self.viewport],
                },
                draws,
                pass,
            )?;
        }
        let mut pixels = vec![0; source.len()];
        unsafe {
            ctx.OMSetRenderTargets(None, None);
            ctx.CopyResource(&self.staging, &self.texture);
            eprintln!("  {label} present");
            let result = self.renderer.chain.Present(0, DXGI_PRESENT(0));
            ensure!(result == S_OK, "Present returned {result:?}");
            let mut map = D3D11_MAPPED_SUBRESOURCE::default();
            eprintln!("  {label} readback");
            ctx.Map(&self.staging, 0, D3D11_MAP_READ, 0, Some(&mut map))?;
            for (y, row) in pixels.chunks_exact_mut(w as usize * 4).enumerate() {
                let data = map.pData.cast::<u8>().add(y * map.RowPitch as usize);
                row.copy_from_slice(std::slice::from_raw_parts(data, row.len()));
            }
            ctx.Unmap(&self.staging, 0);
        }
        // Check the geometric lens bounds independently of the viewport so
        // a full-target triangle cannot silently paint beyond its snapshot.
        for (i, (original, rendered)) in source
            .as_chunks::<4>()
            .0
            .iter()
            .zip(pixels.as_chunks::<4>().0)
            .enumerate()
        {
            if original == rendered {
                continue;
            }
            let (x, y) = ((i as u32 % w) as f32, (i as u32 / w) as f32);
            ensure!(
                draws.iter().any(|d| {
                    let [cx, cy, hw, hh, ..] = d.params;
                    // glass_draw includes the outer antialiasing pixel for continuous corners.
                    let pad = if d.params[14] < 0. {
                        d.params[5].ceil()
                    } else {
                        0.
                    };
                    x >= (cx - hw - pad).floor()
                        && x < (cx + hw + pad).ceil()
                        && y >= (cy - hh - pad).floor()
                        && y < (cy + hh + pad).ceil()
                }),
                "{label} changed a pixel outside all lens bounds at {x}, {y}"
            );
        }
        Ok(pixels)
    }
}

// Translate a high-frequency painted backdrop under two overlapping lenses.
fn stripes([w, h]: [u32; 2], offset: u32) -> Vec<u8> {
    (0..w * h)
        .flat_map(|i| {
            let (x, y) = (i % w, i / w);
            match ((x + y / 3 + offset) / 12) % 3 {
                0 => [58, 170, 240, 255],
                1 => [210, 97, 35, 255],
                _ => [190, 225, 150, 255],
            }
        })
        .collect()
}

fn changed(a: &[u8], b: &[u8], [w, h]: [u32; 2]) -> usize {
    // Restrict to the overlap. Pixels belonging only to the first lens
    // cannot prove that the second lens sampled its predecessor.
    (h * 2 / 5..h * 3 / 5)
        .map(|y| {
            (w * 2 / 5..w / 2)
                .filter(|x| {
                    let i = ((y * w + x) * 4) as usize;
                    a[i..i + 3] != b[i..i + 3]
                })
                .count()
        })
        .sum()
}

fn capture(path: &Path, pixels: &[u8], [w, h]: [u32; 2]) -> Result<()> {
    let rgb: Vec<_> = pixels
        .as_chunks::<4>()
        .0
        .iter()
        .flat_map(|p| [p[2], p[1], p[0]])
        .collect();
    image::save_buffer(path, &rgb, w, h, image::ColorType::Rgb8)?;
    Ok(())
}

fn lenses(frame: &Frame<'_>, scale: f32) -> [Draw; 3] {
    let [w, h] = frame.size;
    let lens = |strength: f32, dx: f32| {
        let mut params = [0.; 28];
        params[..9].copy_from_slice(&[
            w as f32 / 2. + dx * scale,
            h as f32 / 2.,
            96. * scale,
            48. * scale,
            48. * scale,
            scale,
            45. * scale,
            if strength == 1. {
                30. * scale
            } else {
                8. * scale
            },
            strength,
        ]);
        params[15] = 1.;
        params[21..25].fill(1.);
        // Match glass_draw for a single unpadded lens with no group shadow.
        let [cx, cy, hw, hh, ..] = params;
        let x = (cx - hw).floor().max(0.);
        let y = (cy - hh).floor().max(0.);
        Draw {
            viewport: D3D11_VIEWPORT {
                TopLeftX: x,
                TopLeftY: y,
                Width: (cx + hw).ceil().min(w as f32) - x,
                Height: (cy + hh).ceil().min(h as f32) - y,
                ..frame.viewport
            },
            params,
            opacity: 1.,
        }
    };
    let mut a = lens(0.5, -21.);
    a.viewport.Width = a.viewport.Width.min((w / 2) as f32 - a.viewport.TopLeftX);
    let b = lens(1., 21.);
    [a, b, lens(0., 0.)]
}

fn exercise(
    frame: &Frame<'_>,
    scale: f32,
    window: &Window,
    dir: &Path,
    name: &str,
    reference: &mut Option<Vec<u8>>,
) -> Result<Value> {
    let [w, h] = frame.size;
    let input = stripes(frame.size, 0);
    let [a, b, clear] = lenses(frame, scale);
    // Start with a complete frame so the first paint after resizing or
    // restarting is directly comparable to the original.
    let combined = frame.present("combined", &input, &[a, b])?;
    let desktop = window.observe(frame.size, &combined, false)?;
    capture(&dir.join(format!("{name}.png")), &combined, frame.size)?;
    if frame.size == [336, 192] {
        ensure!(
            reference.get_or_insert_with(|| combined.clone()) == &combined,
            "First restored frame differed from original"
        );
    }
    let clipped = frame.present("clipped", &input, &[a])?;
    let mut painted = 0;
    for (index, (src, dst)) in input
        .as_chunks::<4>()
        .0
        .iter()
        .zip(clipped.as_chunks::<4>().0)
        .enumerate()
    {
        if src != dst {
            ensure!(
                (index as u32) % w < w / 2,
                "Clipped half changed at pixel {index}"
            );
            painted += 1;
        }
    }
    ensure!(painted > 1000, "Clipped lens absent");
    let alone = frame.present("alone", &input, &[b])?;
    let reversed = frame.present("reversed", &input, &[b, a])?;
    let moved = frame.present("moved", &stripes(frame.size, 7), &[a, b])?;
    let prior = changed(&alone, &combined, frame.size);
    let order = changed(&reversed, &combined, frame.size);
    let movement = changed(&moved, &combined, frame.size);
    ensure!(
        prior > 100 && order > 100 && movement > 100,
        "Unexpected overlap counts {prior} {order} {movement}"
    );
    let last = frame.present("last", &input, &[clear])?;
    ensure!(
        changed(&last, &input, frame.size) > 100,
        "Clear lens absent"
    );
    if name == "start" {
        for (kind, pixels) in [
            ("clip", clipped),
            ("reverse", reversed),
            ("scroll", moved),
            ("clear", last),
        ] {
            capture(&dir.join(format!("{kind}.png")), &pixels, frame.size)?;
        }
    }
    Ok(json!({"capture":format!("{name}.png"),"clientPixels":[w,h],
        "renderScale":scale,"windowDpi":unsafe{GetDpiForWindow(window.0)},
        "presented":6,"changedInsideClip":painted,"changedOutsideClip":0,
        "changedInOverlap":{"priorLens":prior,"reverse":order,"scroll":movement},
        "desktop":desktop}))
}

fn run(driver: D3D_DRIVER_TYPE, dir: &Path) -> Result<Value> {
    eprintln!("Opening Win32 window");
    let window = Window::new()?;
    let renderer = Renderer::new(&window, driver)?;
    let adapter = renderer.adapter.clone();
    eprintln!("Using {adapter}");
    let mut frames = Vec::new();
    let mut reference = None;
    for (name, size, scale) in [
        ("start", [336, 192], 1.),
        ("fractional", [420, 240], 1.25),
        ("large", [504, 288], 1.5),
        ("double", [672, 384], 2.),
        ("odd", [491, 287], 1.5),
        ("return", [336, 192], 1.),
    ] {
        eprintln!("Resizing {name} to {size:?}");
        window.resize(size)?;
        let frame = renderer.target(size)?;
        frames.push(exercise(&frame, scale, &window, dir, name, &mut reference).context(name)?);
    }
    eprintln!("Releasing original swap chain");
    renderer.shutdown();
    // Explicit release and recreation tests recovery of the renderer's resources.
    // No driver reset or device removal is injected.
    eprintln!("Recreating device");
    let restart = Renderer::new(&window, driver)?;
    ensure!(adapter == restart.adapter, "Adapter changed during restart");
    frames.push(exercise(
        &restart.target([336, 192])?,
        1.,
        &window,
        dir,
        "restart",
        &mut reference,
    )?);
    eprintln!("Releasing replacement swap chain");
    restart.shutdown();
    let observed = frames
        .iter()
        .all(|frame| frame["desktop"]["verified"] == true);
    Ok(
        json!({"schema":1,"architecture":std::env::consts::ARCH,"adapter":adapter,
        "requested":if driver==D3D_DRIVER_TYPE_WARP {"warp"} else {"adapter"},
        "firstFrameIdenticalAfterResize":true,"firstFrameIdenticalAfterRestart":true,
        "desktopVerified":observed,"frames":frames}),
    )
}

pub(super) fn main() -> Result<()> {
    let args: Vec<_> = std::env::args_os().collect();
    let stress = args.len() == 4 && args[3] == "--stress";
    let device_only = args.len() == 4 && args[3] == "--device-only";
    let fractional = args.len() == 4 && args[3] == "--fractional";
    ensure!(
        args.len() == 3 || stress || device_only || fractional,
        "Usage: live_window.exe adapter|warp NEW_OUTPUT_DIRECTORY [--stress|--device-only|--fractional]"
    );
    let driver = match args[1].to_str() {
        Some("adapter") => D3D_DRIVER_TYPE_HARDWARE,
        Some("warp") => D3D_DRIVER_TYPE_WARP,
        _ => anyhow::bail!("Expected adapter or warp"),
    };
    let dir = Path::new(&args[2]);
    fs::create_dir(dir)?;
    let result = if device_only {
        stress::device_only(driver)
    } else if stress {
        stress::run(driver)
    } else if fractional {
        fractional::run(driver, dir)
    } else {
        run(driver, dir)
    };
    eprintln!("Writing report");
    let report = match &result {
        Ok(report) => report.clone(),
        Err(err) => json!({"error":format!("{err:#}")}),
    };
    fs::write(
        dir.join("report.json"),
        serde_json::to_string_pretty(&report)? + "\n",
    )?;
    result?;
    ensure!(
        stress || device_only || report["desktopVerified"] == true,
        "Desktop samples incomplete or mismatched. Inspect report.json."
    );
    Ok(())
}
