//! Match the three 76 × 72 pt Regular lenses in shapes/scene.rs, moving all
//! three horizontally. Each tag sits on a desktop readback point. The next
//! pose waits for observation, so this measures acknowledgment, not cadence.
use super::*;

fn lens(x: f32, dark: bool) -> Draw {
    let mut params = [0.; 28];
    params[..9].copy_from_slice(&[x, 172., 38., 36., 36., 1., 45., 8., 0.5]);
    params[9] = f32::from(dark);
    params[14] = -1.;
    params[15] = 1.;
    params[21..25].fill(1.);
    Draw {
        params,
        opacity: 1.,
        viewport: D3D11_VIEWPORT {
            TopLeftX: x.floor() - 39.,
            TopLeftY: 135.,
            Width: x.ceil() - x.floor() + 78.,
            Height: 74.,
            MaxDepth: 1.,
            ..Default::default()
        },
    }
}

pub(super) fn run(driver: D3D_DRIVER_TYPE, dir: &Path) -> Result<Value> {
    let window = Window::new()?;
    let size = [520, 352];
    window.resize(size)?;
    let renderer = Renderer::new(&window, driver)?;
    let frame = renderer.target(size)?;
    let mut input: Vec<u8> = (0..520 * 352)
        .flat_map(|i| match i % 520 {
            0..100 => [44, 44, 44, 255],
            100..180 => [178, 178, 178, 255],
            180..260 => [116, 50, 146, 255],
            260..340 => [45, 157, 226, 255],
            340..420 => [117, 92, 31, 255],
            _ => [207, 223, 233, 255],
        })
        .collect();
    let chain = &renderer.chain;
    // Prime the swap chain. The first DXGI sample can be disjoint or all zero.
    frame.present("warmup", &input, &[lens(260., false)])?;
    unsafe {
        DwmFlush()?;
        let _ = chain.GetFrameStatistics(&mut DXGI_FRAME_STATISTICS::default());
    }
    let mut rows = Vec::new();
    for (theme, dark) in [("light", false), ("dark", true)] {
        for step in 0..=32 {
            let quarter = match step {
                0..=8 => step,
                9..=24 => 16 - step,
                _ => step - 32,
            };
            let draws = [100., 260., 420.].map(|x| lens(x + quarter as f32 / 4., dark));
            let tag = (520 * (352 * 5 / 6) + 260) * 4;
            input[tag..tag + 4].copy_from_slice(&[
                192,
                16 + 6 * step as u8,
                if dark { 128 } else { 64 },
                255,
            ]);
            let label = format!("{theme}-{step}");
            // Stop at the origin and both turning points. The very next
            // present must move the lenses without a preparatory redraw.
            let pause = if matches!(step, 1 | 9 | 25) {
                let before = unsafe { chain.GetLastPresentCount()? };
                let idle = std::time::Instant::now();
                std::thread::sleep(std::time::Duration::from_millis(400));
                window.pump()?;
                let after = unsafe { chain.GetLastPresentCount()? };
                ensure!(before == after, "Unexpected idle present before {label}");
                Some(json!({"id":after,"idleUs":idle.elapsed().as_micros() as u64}))
            } else {
                None
            };
            let start = std::time::Instant::now();
            let pixels = frame.present(&label, &input, &draws)?;
            let id = unsafe { chain.GetLastPresentCount()? };
            let visible = window.observe(size, &pixels, true)?;
            ensure!(
                visible["verified"] == true,
                "Desktop mismatch {label}: {visible}"
            );
            let observed = start.elapsed().as_micros() as u64;
            // SyncQPCTime belongs to SyncRefreshCount. It is not a presentation timestamp.
            let mut samples = Vec::new();
            for attempt in 0..3 {
                if attempt > 0 {
                    // Refresh the counters without presenting again.
                    unsafe {
                        DwmFlush()?;
                    }
                }
                let mut stats = DXGI_FRAME_STATISTICS::default();
                let dxgi = match unsafe { chain.GetFrameStatistics(&mut stats) } {
                    Ok(()) => {
                        json!({"present":stats.PresentCount,"refresh":stats.PresentRefreshCount,
                                "sync":stats.SyncRefreshCount,"syncQpc":stats.SyncQPCTime})
                    }
                    Err(e) => json!({"error":e.code().0}),
                };
                let received = dxgi["present"] == id && stats.PresentRefreshCount > 0;
                samples.push(dxgi);
                if received {
                    break;
                }
            }
            let dxgi = samples.pop().unwrap();
            capture(&dir.join(format!("{label}.png")), &pixels, size)?;
            rows.push(json!({"theme":theme,"step":step,"submitted":id,
                "observedUs":observed,"desktop":visible,"dxgi":dxgi,"earlier":samples,"pause":pause}));
        }
    }
    Ok(
        json!({"schema":2,"mode":"fractional","adapter":renderer.adapter,"desktopVerified":true,
        "windowDpi":unsafe{GetDpiForWindow(window.0)},"poses":rows}),
    )
}
