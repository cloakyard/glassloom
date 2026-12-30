# Windows 11 ARM64 in UTM

The [December 30 D3D11 replay](plan/README.md) compared cached geometry and smaller pixel transfers on both drivers. All 80 offscreen PNGs matched a same-day baseline and all 22 live captures matched the previous run. VirtIO process handles still grew during recovery.

The [December 28 lockfile recheck](probe-refresh/README.md) repeated the offscreen suite on build 26300.10251. Both renderers reproduced every archived PNG. The live windows, controls and recovery studies below retain their original measurements.

We ran the [0.3 D3D11 readback tests](../../../crates/glassloom/tests/d3d11.rs) as native ARM64 code on Windows 11 Pro 26H2 build 26300.9457. UTM 5.0.9 exposed a Red Hat VirtIO GPU 3D controller and Microsoft WARP. The [environment report](environment.json) identifies the compiler, package, shader and adapter. The PowerShell probe ran under AMD64 emulation. The Rust binary reported `aarch64` on both paths.

The 0.3 Windows renderer acceptance target is this signed-in ARM64 guest. Physical Windows hardware is a follow-up. To recheck the saved live captures, desktop controls and Edge touch sequences on any host with Python, NumPy and Pillow, run the following command from the repository root.

```sh
python3 scripts/verify-windows-arm64.py
```

## Live windows

The [D3D11 probe](../../../ports/windows/live-window.md) presented 42 frames each on [VirtIO](live/virtio/report.json) and [WARP](live/warp/report.json) through a three-buffer flip swap chain. At seven checkpoints, all 315 sampled desktop pixels per renderer matched the corresponding backbuffer on the first read. Clipped glass left the other half unchanged. Reversing the order of overlapping lenses and moving the backdrop changed the overlap. Returning to the original size and recreating the device both reproduced the initial frame exactly.

We varied the render scale from 1× through 1.25×, 1.5× and 2× on a 96 DPI desktop. The [cross-renderer comparison](live/comparison.json) measures differences between the two backbuffers. Over painted pixels the mean absolute difference at 1× was 0.06747 levels out of 255, with a maximum of 1. The largest difference occurred at [491 × 287 on VirtIO](live/virtio/odd.png) versus [WARP](live/warp/odd.png), with a mean of 2.02529 and a maximum of 32. This needs investigation.

The first probe used an oversized viewport and painted 2,016 pixels beyond the initial lens bounds. The checker caught it. The corrected probe uses GPUI's outward-rounded lens bounds. We also replaced repeated screen reads with one in-memory client copy after a WARP run exceeded the time limit.

### Repeated recovery

Each cycle changed the client from portrait to landscape, minimized and restored the window, then created a fresh device and swap chain. The first restored frame had to match a fresh rendering byte for byte. No additional presents occurred during 200 sampled idle intervals of at least 20 ms. These are probe measurements. A full app can redraw for other reasons.

| Measured over 100 cycles per path | VirtIO | WARP |
| --- | --- | --- |
| Restored frames matched | [100 / 100](live/stress-virtio/report.json) | [100 / 100](live/stress-warp/report.json) |
| Presents | 300 | 300 |
| Process handles after cycles 1 and 100 | 195 → 393 | 186 → 186 |
| Device creation alone, first settled to final | [126 → 225](live/device-virtio/report.json) | [126 → 126](live/device-warp/report.json) |

**Open issue.** The [full recovery replay](live/stress.json) gained 198 handles on VirtIO. Creating and releasing D3D11 devices alone reproduced a gain of 99 after warmup and a final one-second wait. That run created no window, swap chain, shaders or glass resources. Ownership of the handles and the rest of the difference remain unresolved. Routine GPUI resizing keeps the device. The replay deliberately replaces it each cycle. Neither run injects a driver failure or suspends the operating system.

## Native controls

We ran [portable ARM64 GPUI apps](../../../ports/windows/arm64.md) on VirtIO at 96 DPI. The harness used x64 Python 3.13.12 under emulation for Win32 mouse, keyboard, touch and pen injection and UI Automation. The archive contains 488 desktop captures. The [glass](desktop/surface/glass/initial.png) and [opaque](desktop/surface/opaque/initial.png) versions differed at [15,481 pixels](desktop/surface/results.json), all within the capsule. Restoring the original size recovered the original image.

| Study | Observations |
| --- | --- |
| Rust and API tests | Both [glass](desktop/suites/glass-glassloom.txt) and [fallback](desktop/suites/fallback-glassloom.txt) passed 438 library and 57 API, calibration, Search and column tests each. Separate suites passed [16 gesture tests](desktop/desktop_touch.txt) and [four IME tests](desktop/windows_ime.txt). |
| Linked ranges | [33 UI Automation states](desktop/ranges/ranges.json), six edits, [17 touch states](desktop/touch/ranges.json) and [13 pen states](desktop/pen/pen.json). Simulated DPI messages covered 96, 120, 144 and 192 in one window. |
| Touch and pen | [Switch](desktop/contacts/switch/toggle.json) and [split dividers](desktop/contacts/splits/ranges.json) matched 21 and 16 frames. [Calendar](desktop/contacts/calendar/calendar.json), [targets](desktop/contacts/touch_targets/touch_targets.json) and [menu](desktop/contacts/menu/) passed 21, 29 and 12 states. [Pen input](desktop/contacts/pen/) exercised row moves, cancellation and text selection. |
| Rows and tables | [64 touch states and 37 callbacks](desktop/contacts/rows/rows.json). The table passed [24 baseline states and 37 edits](desktop/table/results.json) plus [24 group states](desktop/table/group-results.json) using the [archived SwiftUI checkpoints](../../interaction/table/groups.json). |
| Text | [Mixed-direction text](desktop/mixed-text/selections.json) matched 11 selections and 16 visible fragments across two fields. The [DPI replay](desktop/text-dpi/) matched 30 selections and 47 fragments. Injected composition passed 32 value and selection checks and matched 18 input method forms to painted carets in [single-line](desktop/ime/title/ime.json) and [wrapped](desktop/ime/wrap/ime.json) text. |
| Navigation and actions | [13 navigation](desktop/navigation/results.json) and [16 row-action](desktop/actions/results.json) states compared with SwiftUI. [15 assistive states](desktop/accessibility/results.json) checked control roles, focus and activation. |
| Settings | [13 linked-window states](desktop/library/results.json), [10 rapid close and reopen checkpoints](desktop/settings-fast-close/results.json) and [22 UI Automation states](desktop/settings-access/results.json), including 21 shared with SwiftUI. |

In the first row replay the table reached the top before the interrupting contact arrived, causing an unwanted selection. With tracing enabled it reached the top even when the contact caught a running animation. The [replay](../../../ports/windows/control_touch.py) now distributes the same 160-pixel catch stroke over five moves instead of two. The [trace](desktop/contacts/rows/app.log) shows an interrupted coast. The table stopped at [Clip 08](desktop/contacts/rows/release-158.png), stayed there [600 ms later](desktop/contacts/rows/release-159.png) and returned to the top on the next fling. Station 02 remained selected until the [deliberate tap](desktop/contacts/rows/release-162.png). A second replay with tracing off also passed all 64 states and 37 callbacks.

Foreground acquisition and slow inspector startup interrupted early replays. The [desktop harness](../../../ports/windows/desktop.py) checks foreground ownership and can activate the test window through its unobscured title bar. The [UI Automation reader](../../../ports/windows/read-controls.ps1) reuses one process while resolving controls afresh. A 27-node read took 9.78 seconds cold, followed by 265, 148 and 120 ms. These timings include automation overhead.

## Direct3D results

| Check | VirtIO adapter | Microsoft WARP |
| --- | --- | --- |
| Dedicated adapter or standard suite | [5 passed](virtio/tests.txt) | [22 passed](warp/tests.txt) |
| Rerun from the portable ZIP | [5 passed](virtio/portable.txt) | [22 passed](warp/portable.txt) |
| Control fixtures and SwiftUI comparisons | [34 crops](virtio/summary.json) | [34 crops](warp/summary.json) |
| Largest interior mean error against WebGPU over 24 active crops | [0.143 / 255](virtio/capsules.json) | [1.875 / 255](warp/capsules.json) |
| Moving stripes, camera and brick | [2,021 positions](virtio/motion/results.json) | [2,021 positions](warp/motion/results.json) |
| Largest channel error against a full copy in 15 scenes | [1 / 255](virtio/snapshots.json) | [1 / 255](warp/snapshots.json) |

The five adapter tests request the system D3D11 adapter directly and fail if its creation fails. The standard suite runs those same five rendering cases through WARP plus 17 geometry and shader checks. Each path used D3D feature level 10.1. An earlier shell check could create both shader stages at 11.0. The two modes saved their outputs separately.

The tests cover paint order, clipping, opacity, groups, previous-frame mip reuse, Clear, Regular, Frosted, increased contrast and inactive windows. [VirtIO Clear](virtio/light/clear-hlsl.png), [Regular](virtio/light/regular-hlsl.png) and [Frosted](virtio/light/frosted-hlsl.png) are captured pixels. A successful comparison means the particular fixture met its acceptance limits. For example, Regular in light appearance still differed from SwiftUI by 4.05 levels on average in the interior. See [optical thresholds](../../../scripts/verify-windows.py).

At 1920 × 1080 with 24 lenses the planned path copied 1,658,880 pixels in eight passes compared with 49,766,400 pixels for full copies. Medians over six samples fell from 8.05 to 5.70 ms on VirtIO and from 204.18 to 21.91 ms on WARP. The ARM64 test binary used optimization level 1. These are offscreen test timings with transfers. They cannot establish presentation latency or performance on physical Windows GPUs.

## Edge controls

Open the [VirtIO report](edge/virtio/result.json) and [SwiftShader report](edge/swiftshader/result.json) from the same ZIP in Edge 152.0.4191.66. Both used WebGL 2. The default run reported ANGLE over Direct3D 11 on VirtIO. The browser offered no WebGPU adapter. The second run explicitly requested software rendering.

| State | VirtIO | SwiftShader |
| --- | --- | --- |
| Fader at 51% | [Light](edge/virtio/fader-light.png) · [Dark](edge/virtio/fader-dark.png) | [Light](edge/swiftshader/fader-light.png) · [Dark](edge/swiftshader/fader-dark.png) |
| Background reversed | [Light](edge/virtio/reversed-light.png) · [Dark](edge/virtio/reversed-dark.png) | [Light](edge/swiftshader/reversed-light.png) · [Dark](edge/swiftshader/reversed-dark.png) |
| Route, Search and return | [Route](edge/virtio/coast-route.png) · [Bay](edge/virtio/coast-search.png) · [Result](edge/virtio/coast-result.png) | [Route](edge/swiftshader/coast-route.png) · [Bay](edge/swiftshader/coast-search.png) · [Result](edge/swiftshader/coast-result.png) |

An initial attempt in service session 0 could not open a test page. The [Edge harness](../../../ports/windows/edge/README.md) now uses the signed-in desktop. The first software attempt timed out entering Search. A test could aim at a moving field or capture the new page while the glass still covered the previous tab. The harness waits for the two transitions, checks the actual hit point and records focus delivery. One software run alongside a second Edge profile ended after the first background reversal with an incomplete report. Repeating it alone produced all seven captures. In both completed runs the selected marker returned to the Route center at 160 CSS pixels after submitting Search.

This covers a 390 × 720 CSS pixel viewport with emulated color schemes and browser mouse and keyboard events. Label colors are observations. They do not establish contrast compliance on arbitrary imagery.

The additional [VirtIO](edge/virtio-touch/result.json) and [SwiftShader](edge/swiftshader-touch/result.json) touch runs each passed 52 states with eight captures. Reversing the backdrop changed all five automatic labels from white to black. After a 230 ms hold the fader crossed both stops, rolled back on cancel and committed once on the next drag. A 240 ms tab hold previewed Saved, canceled back to Guide, then reversed to Route on the next drag. Standard motion ran at 1× and 1.25×, reduced motion at 1.5× and 2×. Scale and motion preference varied together.

## Reproduce from a Mac

Install the Rust standard library for `aarch64-pc-windows-gnullvm` and make the ARM64 Windows linker from LLVM-MinGW available on `PATH`. This standalone manifest builds the production passes without building GPUI. From the repository root in Bash or zsh run the following.

```sh
set -e
rustup target add aarch64-pc-windows-gnullvm
export CARGO_TARGET_AARCH64_PC_WINDOWS_GNULLVM_LINKER=aarch64-w64-mingw32-clang
export CARGO_PROFILE_DEV_OPT_LEVEL=1 CARGO_PROFILE_DEV_DEBUG=0 CARGO_INCREMENTAL=0
mkdir -p target
cargo test --locked --manifest-path ports/windows/Cargo.toml --test d3d11 \
  --target aarch64-pc-windows-gnullvm --no-run --message-format=json > target/d3d-build.jsonl
exe=$(python3 -c 'import json,sys; exe, = [m["executable"] for m in map(json.loads,sys.stdin) if m.get("executable")]; print(exe)' < target/d3d-build.jsonl)
python3 scripts/package-windows-probe.py "$exe" target/Glassloom-ARM64.zip
```

Transfer the ZIP to Windows, check its printed SHA-256 and extract to a new directory. In PowerShell from that directory, run both commands and check their exit codes.

```powershell
.\Run-Glassloom.cmd
if ($LASTEXITCODE) { throw "WARP failed" }
.\Run-Glassloom.cmd adapter
if ($LASTEXITCODE) { throw "Adapter failed" }
```

Copy the resulting `warp` and `adapter` directories back under `target/windows-arm` on the development machine. With NumPy and Pillow installed, grade the output from the repository root.

```sh
set -e
for mode in warp adapter; do
  base=target/windows-arm/$mode
  python3 scripts/verify-windows.py "$base" --readback --contrast --web-capsules
  python3 scripts/verify-windows-snapshots.py "$base/snapshots.json"
  python3 scripts/button_optics.py "$base/motion"
done
```

The archive includes all static crops and a digest of every PNG for [VirtIO](virtio/sha256.json) and [WARP](warp/sha256.json). The six larger motion sheets per backend stay local with their measured summaries in Git. Regenerate them with the steps above.

**Limits.** Spoken Narrator output, an installed IME's candidate window, native dark appearance in this session, HDR, actual monitor transfers, system suspend and unexpected device loss remain unverified. Physical GPU and touchscreen results are outside the Windows 0.3 target. Injected contacts, simulated scale changes and WebGL 2 cannot establish physical latency, full control parity or a performance advantage over SwiftUI.
