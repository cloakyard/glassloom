//! Repeated client rotation, minimize and restore on a single probe HWND.
use super::*;
use std::{
    mem::size_of,
    thread,
    time::{Duration, Instant},
};
use windows::Win32::{
    Graphics::Dwm::{DWMWA_TRANSITIONS_FORCEDISABLED, DwmSetWindowAttribute},
    System::{ProcessStatus::*, Threading::*},
};

const LANDSCAPE: [u32; 2] = [336, 240];
const PORTRAIT: [u32; 2] = [240, 336];
const CYCLES: u32 = 100;
const IDLE_MS: u64 = 20;

fn restore(window: &Window) -> Result<()> {
    unsafe {
        let _ = ShowWindow(window.0, SW_SHOWMINNOACTIVE);
        window.pump()?;
        ensure!(IsIconic(window.0).as_bool(), "Minimize failed");
        let _ = ShowWindow(window.0, SW_SHOWNOACTIVATE);
        window.pump()?;
        ensure!(!IsIconic(window.0).as_bool(), "Restore failed");
        let mut rect = RECT::default();
        GetClientRect(window.0, &mut rect)?;
        ensure!(
            [rect.right as u32, rect.bottom as u32] == LANDSCAPE,
            "Resized while minimizing"
        );
    }
    Ok(())
}

// Observe process memory separately from DXGI's process-local segment
// accounting. A virtual device may not publish either video memory counter.
fn resources(renderer: &Renderer) -> Result<Value> {
    unsafe {
        let process = GetCurrentProcess();
        let bytes = size_of::<PROCESS_MEMORY_COUNTERS_EX>() as u32;
        let mut info = PROCESS_MEMORY_COUNTERS_EX {
            cb: bytes,
            ..Default::default()
        };
        K32GetProcessMemoryInfo(process, std::ptr::from_mut(&mut info).cast(), bytes).ok()?;
        let mut handles = 0;
        GetProcessHandleCount(process, &mut handles)?;
        let adapter = renderer
            .device
            .cast::<IDXGIDevice>()?
            .GetAdapter()?
            .cast::<IDXGIAdapter3>()
            .ok();
        let usage = |segment| -> Option<u64> {
            let mut values = DXGI_QUERY_VIDEO_MEMORY_INFO::default();
            adapter
                .as_ref()?
                .QueryVideoMemoryInfo(0, segment, &mut values)
                .ok()?;
            Some(values.CurrentUsage)
        };
        Ok(json!({
            "handles":handles,
            "gdi": GetGuiResources(process,GR_GDIOBJECTS),
            "user": GetGuiResources(process,GR_USEROBJECTS),
            "workingSetBytes":info.WorkingSetSize,
            "peakWorkingSetBytes":info.PeakWorkingSetSize,
            "privateBytes":info.PrivateUsage,
            "dxgiLocalBytes":usage(DXGI_MEMORY_SEGMENT_GROUP_LOCAL),
            "dxgiNonLocalBytes":usage(DXGI_MEMORY_SEGMENT_GROUP_NON_LOCAL)
        }))
    }
}

fn paint(renderer: &Renderer, size: [u32; 2], phase: u32) -> Result<Vec<u8>> {
    let frame = renderer.target(size)?;
    let [a, b, _] = lenses(&frame, 1.);
    let source = stripes(size, phase);
    let pixels = frame.present("stress", &source, &[a, b])?;
    ensure!(
        changed(&pixels, &source, size) > 100,
        "Missing glass in overlap"
    );
    Ok(pixels)
}

pub(super) fn run(driver: D3D_DRIVER_TYPE) -> Result<Value> {
    let started = Instant::now();
    let window = Window::new()?;
    unsafe {
        // Affect this HWND only. Never change the desktop animation preference.
        let disable = 1i32;
        DwmSetWindowAttribute(
            window.0,
            DWMWA_TRANSITIONS_FORCEDISABLED,
            std::ptr::from_ref(&disable).cast(),
            size_of::<i32>() as u32,
        )?;
    }
    window.resize(LANDSCAPE)?;
    let mut renderer = Renderer::new(&window, driver)?;
    let name = renderer.adapter.clone();
    let mut rows = Vec::with_capacity(CYCLES as usize);
    for cycle in 1..=CYCLES {
        eprintln!("Recovery cycle {cycle}/{CYCLES}");
        // Change the same deterministic stripe pattern before each restoration
        // so a frame left over from the previous cycle cannot match.
        let phase = (7 * cycle) % 36;
        window.resize(PORTRAIT)?;
        paint(&renderer, PORTRAIT, (phase + 11) % 36).context("portrait")?;
        window.resize(LANDSCAPE)?;
        restore(&window)?;
        let first = paint(&renderer, LANDSCAPE, phase).context("restored")?;
        renderer.shutdown();
        renderer = Renderer::new(&window, driver).context("recreating device")?;
        ensure!(renderer.adapter == name, "Changed adapter at cycle {cycle}");
        let fresh = paint(&renderer, LANDSCAPE, phase).context("fresh")?;
        ensure!(
            first == fresh,
            "Cycle {cycle} restored pixels differ from fresh paint"
        );
        let before = unsafe { renderer.chain.GetLastPresentCount()? };
        let idle = Instant::now();
        thread::sleep(Duration::from_millis(IDLE_MS));
        window.pump()?;
        let after = unsafe { renderer.chain.GetLastPresentCount()? };
        ensure!(
            before == after,
            "Cycle {cycle} changed present count during idle"
        );
        rows.push(json!({
            "cycle":cycle,"phase":phase,
            "idleUs":idle.elapsed().as_micros() as u64,
            "before":before,"after":after,"resources":resources(&renderer)?
        }));
    }
    renderer.shutdown();
    Ok(json!({
        "schema":1,"mode":"stress","architecture":std::env::consts::ARCH,"adapter":name,
        "requested":if driver==D3D_DRIVER_TYPE_WARP {"warp"} else {"adapter"},
        "windowDpi":unsafe{GetDpiForWindow(window.0)},
        "portrait":PORTRAIT,"landscape":LANDSCAPE,
        "restoredFramesIdentical":rows.len(),"presented":rows.len()*3,
        "idleMs":IDLE_MS,"idlePresents":0,"elapsedMs":started.elapsed().as_millis() as u64,
        "cycles":rows
    }))
}

fn handles() -> Result<u32> {
    let mut count = 0;
    unsafe {
        GetProcessHandleCount(GetCurrentProcess(), &mut count)?;
    }
    Ok(count)
}

// Keep the same device settings and cleanup as the live run, without
// creating any windows, swap chains, render resources or shader bytecode.
pub(super) fn device_only(driver: D3D_DRIVER_TYPE) -> Result<Value> {
    let started = Instant::now();
    let mut rows = Vec::with_capacity(CYCLES as usize);
    let mut name = String::new();
    let mut baseline = 0;
    for cycle in 1..=CYCLES {
        let before = handles()?;
        let (device, context) = new_device(driver)?;
        if cycle == 1 {
            // Resolve the name only once. Exclude first-use allocations from
            // the growth measurement over the remaining 99 bare device cycles.
            let desc = unsafe { device.cast::<IDXGIDevice>()?.GetAdapter()?.GetDesc()? };
            name = String::from_utf16_lossy(desc.Description.split(|v| *v == 0).next().unwrap());
        }
        let active = handles()?;
        unsafe {
            context.ClearState();
            context.Flush();
        }
        drop(device);
        drop(context);
        let released = handles()?;
        thread::sleep(Duration::from_millis(IDLE_MS));
        let settled = handles()?;
        if cycle == 1 {
            baseline = settled;
        }
        rows.push(json!({
            "cycle":cycle,"before":before,"active":active,"released":released,"settled":settled
        }));
    }
    // Distinguish persistent growth from deferred driver cleanup.
    thread::sleep(Duration::from_secs(1));
    let final_count = handles()?;
    Ok(json!({
        "schema":1,"mode":"device-only","architecture":std::env::consts::ARCH,
        "adapter":name,"requested":if driver==D3D_DRIVER_TYPE_WARP {"warp"} else {"adapter"},
        "idleMs":IDLE_MS,"finalWaitMs":1000,"firstSettledHandles":baseline,
        "finalHandles":final_count,"growthAfterWarmup":i64::from(final_count)-i64::from(baseline),
        "elapsedMs":started.elapsed().as_millis() as u64,"cycles":rows
    }))
}
