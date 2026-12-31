# Validate a live Direct3D 11 window

The [standalone probe](examples/live_window/probe.rs) renders the production [GlassPass](renderer/glass_d3d11.rs) and [glass shader](renderer/glass.hlsl) into a Win32 window. It uses an HWND swap chain with three BGRA8 buffers, flip sequential presentation, no scaling and ignored alpha. This isolates the renderer from GPUI controls and window management. For the complementary offscreen suite, see [Windows ARM64](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/arm64/README.md).

## Build

From a Windows checkout with the native Rust toolchain and Windows SDK, run the following.

```powershell
cargo build --locked --manifest-path ports/windows/Cargo.toml --example live_window
if ($LASTEXITCODE) { throw "Build failed" }
Set-Location ports/windows/target/debug/examples
```

To cross-build from a Mac for ARM64 Windows, put the ARM64 Windows linker from LLVM-MinGW on your path and run these commands from the repository root.

```sh
set -e
rustup target add aarch64-pc-windows-gnullvm
export CARGO_TARGET_AARCH64_PC_WINDOWS_GNULLVM_LINKER=aarch64-w64-mingw32-clang
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 CARGO_INCREMENTAL=0
cargo build --locked --manifest-path ports/windows/Cargo.toml \
  --target aarch64-pc-windows-gnullvm --example live_window
```

Copy `ports/windows/target/aarch64-pc-windows-gnullvm/debug/examples/live_window.exe` to a writable directory in Windows and open PowerShell there. If you set `CARGO_TARGET_DIR`, replace `ports/windows/target` with its value in either procedure.

## Run

Keep the signed-in desktop unlocked and the test window visible. Use a fresh directory name for each run. The probe resizes its own window, leaves display settings unchanged and closes on exit.

```powershell
.\live_window.exe adapter live-adapter
if ($LASTEXITCODE) { throw "Inspect live-adapter/report.json" }
.\live_window.exe warp live-warp
if ($LASTEXITCODE) { throw "Inspect live-warp/report.json" }
```

The first run explicitly requests the default D3D11 adapter. The second requests WARP. There is no retry on a different driver. A VM can expose a virtual adapter when the application requests hardware acceleration.

Each run saves `report.json` and eleven RGB PNGs. Recheck a pair with NumPy and Pillow installed, passing the two output directories to the [offline checker](verify-live-window.py).

```sh
python3 ports/windows/verify-live-window.py live-adapter live-warp
```

The checker verifies both runs separately and prints the mean absolute and maximum per-channel differences between corresponding captures, in levels out of 255. The `meanPainted` value uses only pixels where either output differs from the original stripes. This prevents untouched pixels from masking differences in the glass. Cross-driver differences are descriptive.

## Read the report

- **Presentation.** Each of seven checkpoints issues six `Present` calls. The first frame at each checkpoint is compared with 45 points on the composed desktop after `DwmFlush`. One GDI `BitBlt` copies the client rectangle to a temporary top-down bitmap in memory. The probe waits for that transfer with `GdiFlush`. Each point must belong to the test window before and after the copy, and match its backbuffer within two levels per RGB channel. If a read misses the threshold, the probe waits for up to four more compositor flushes without repainting. The `desktop.attempts` array preserves every read, including the first, and `desktop.retries` counts extra reads. A pass after a retry establishes eventual agreement only. An obscured window, desktop lock, animation or display color conversion can prevent confirmation. The probe saves only its own backbuffer pixels.
- **Compositing.** Each draw uses the lens bounds rounded outward to pixels. Every presented backbuffer must preserve the painted stripes outside those bounds. A Regular capsule clipped at the viewport midpoint must leave the entire right half untouched. The overlap under a Frosted capsule must change when the previous lens is omitted, when the order reverses and when the stripes move seven pixels. Clear must alter the stripe image. The offline checker reconstructs the stripe colors to verify the clip and remeasures the overlap for the two saved variants.
- **Scale.** The reported `renderScale` changes lens geometry and shader inputs at 1×, 1.25×, 1.5× and 2×. There is also an odd 491 × 287 target. `windowDpi` records the OS setting separately. Changing this test scale does not simulate a monitor transition.
- **Recovery.** The first layered frame after returning to the initial size and after rebuilding the device, context and swap chain must equal the original byte for byte. This is planned resource replacement. Driver removal and GPU resets remain untested.
- **Limits.** This probe uses synthetic draw commands. It cannot establish physical touch behavior, accessibility, full GPUI integration, frame pacing or optical parity with SwiftUI.

## Check fractional lens movement

Use a 96 DPI desktop. After one warmup, the [fractional probe](examples/live_window/fractional.rs) steps three Regular lenses horizontally in quarter-point increments, reversing twice in each appearance.

```powershell
.\live_window.exe adapter fractional-adapter --fractional
if ($LASTEXITCODE) { throw "Inspect fractional-adapter/report.json" }
.\live_window.exe warp fractional-warp --fractional
if ($LASTEXITCODE) { throw "Inspect fractional-warp/report.json" }
```

Copy the two directories into a disposable checkout under `target/`. From that checkout, [restore the reference inputs](../../docs/integration.md#recheck-the-archived-comparisons) and compare each driver with SwiftUI.

```sh
python3 scripts/restore-study.py --fetch evidence/verification/shapes/fractional \
  evidence/verification/shapes/sweeps 'evidence/interaction/shapes/*/swiftui/mask.png'
python3 scripts/verify-default-sweeps.py --window target/fractional-adapter
python3 scripts/verify-default-sweeps.py --window target/fractional-warp
```

Each of the 66 poses must match the visible 520 × 104 pixel strip within two levels per channel. The checker requires a matching DXGI presentation ID and an advancing refresh count for each pose. It reports the original 2× and matched 1× optical comparisons separately. The probe waits for confirmation between steps, so these results cannot establish continuous frame pacing.

Schema 2 pauses for 400 ms at the origin and both reversals in each appearance. The present count must stay fixed while idle. After each pause, the first desktop read and first DXGI query must agree with the next pose. The printed time includes desktop readback.

On Windows 11 ARM64 build 26300.10251 in UTM at 96 DPI, two VirtIO and three WARP runs passed all 30 resumptions. Every strip matched exactly, but DXGI confirmed only 323 of 330 poses. One more VirtIO launch failed before the first pose because no client samples were visible. Adding 1 ms between queries in four experimental runs still missed four of 264 confirmations. The probe retains its original retry timing.

Against SwiftUI on macOS 27.3.1, each run passed 96 of 96 horizontal half-point changes at matched 1× and 32 at the original 2×. At 1× the right rim accounted for 51.7–51.8% of the light appearance error. Its motion gain was 1.405 in light appearance and 1.046–1.047 in dark appearance. Excess gain and intermittent DXGI confirmation remain open.

## Check continuous GPUI input

Build `scripts/build-windows-arm64 -o target/shapes.zip shapes`. In a foreground Windows session at 96 DPI, run `python ports/windows/shape_fractional.py shapes.exe target/motion --matrix --ungated` for the visible-client check. For a separate swap-chain check, instrument a disposable build of `shapes.exe --fractional`. Record the pose on render, the ID from `GetLastPresentCount` after each successful present and the count and refresh from `GetFrameStatistics` on a separate 1 ms poll. Count a pose only if one of its submissions has a matching ID and an advancing refresh.

On Windows 11 ARM64 (build 26300, UTM VirtIO), wait 5.5 seconds and post 33 C key presses per sweep at 30, 60, 60, 30, 60, 30, 30 and 60 Hz. Leave 400 ms between sweeps. In two runs before the change, DXGI confirmed 526 of 528 poses. In two runs with the change it confirmed 527, including 264 of 264 at 60 Hz. The first update after startup lacked a receipt in one run. A separate cold baseline with 1.7 seconds of warmup coalesced 22 early updates.

Between 60 and 350 ms after the final key of each sweep, redundant submissions fell from 556 to zero. Total submissions fell from 2,422 to 1,650. At 60 Hz the p95 time from posting input to return from the confirmed present was 11.31–12.42 ms before and 12.52–12.79 ms after. This measures CPU return time. Display latency and continuous physical touch remain unverified.

In each revised run, inject 12 failures immediately after releasing the old target before the first frame. Alternate widths one and two pixels above the original, check that drawing without a target fails safely, retry the same size and restore the original width. All 24 retries succeeded. Physical device removal remains untested.

## Repeat 100 recovery cycles

Use `--stress` with new output directories to run the [recovery replay](examples/live_window/stress.rs). The ordinary capture command above is unchanged. Test each driver in its own run.

```powershell
.\live_window.exe adapter stress-adapter --stress
if ($LASTEXITCODE) { throw "Inspect stress-adapter/report.json" }
.\live_window.exe warp stress-warp --stress
if ($LASTEXITCODE) { throw "Inspect stress-warp/report.json" }
```

The replay changes only the probe window. It disables that window's transitions, switches its client size between portrait (240 × 336 pixels) and landscape (336 × 240), minimizes and restores it, and checks the reported window state. Each cycle advances a deterministic stripe pattern behind overlapping clipped Regular and Frosted lenses. It presents the portrait, the first restored landscape frame and a fresh landscape paint after replacing the device and swap chain. The last two backbuffers must match byte for byte, with no retry. Stress mode writes just `report.json`.

After the fresh paint the probe reads DXGI's last present count, requests a 20 ms pause, pumps messages and checks the count again. The report includes actual idle intervals and process statistics for each cycle. Run the paired verification on the two output directories.

```sh
python3 ports/windows/verify-live-window.py stress-adapter stress-warp --stress
```

The summaries show the first, last, minimum and maximum readings for process handles, GDI and USER objects, working set, private bytes and DXGI memory segments. A missing segment counter appears as `null`. Values are observations at cycle boundaries. They cannot establish peak GPU residency or the number of live D3D resources. Process memory includes the running report and driver allocations.

Stress mode checks the probe's backbuffer and present counter. Use the ordinary run above to compare desktop pixels. The test leaves system power and display orientation unchanged. Physical rotation, suspend and resume, keyed artwork replacement, driver failure during startup or drawing, and idle behavior in a full GPUI app remain open.

## Isolate handle growth

Run this control if process handles rise during the recovery replay. Use the same executable, interactive session and adapter choices. Request fresh output directories.

```powershell
.\live_window.exe adapter device-adapter --device-only
if ($LASTEXITCODE) { throw "Inspect device-adapter/report.json" }
.\live_window.exe warp device-warp --device-only
if ($LASTEXITCODE) { throw "Inspect device-warp/report.json" }
```

Each process creates and drops 100 bare D3D11 devices and immediate contexts with the same feature level, flags, state clearing and flush as the recovery replay. It skips window creation, swap chains, presentation, glass, shaders and GPU memory queries. Only the first cycle reads the adapter name.

Each row in `report.json` records the process handle count before creation, while the device is active, immediately after release and after a 20 ms wait. The probe waits another second after the last cycle for deferred cleanup. `growthAfterWarmup` measures the final count relative to the first settled count. Exit success means the diagnostic completed. Growth here establishes that repeated device initialization and teardown alone can reproduce a rise. It cannot identify the owner of individual handles or rule out additional resource growth in a live renderer.
