# Validate a live Direct3D 11 window

The [standalone probe](examples/live_window/probe.rs) renders the production [GlassPass](renderer/glass_d3d11.rs) and [glass shader](renderer/glass.hlsl) into a Win32 window. It uses an HWND swap chain with three BGRA8 buffers, flip sequential presentation, no scaling and ignored alpha. This isolates the renderer from GPUI controls and window management. For the complementary offscreen suite, see [Windows ARM64](../../evidence/windows/arm64/README.md).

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
