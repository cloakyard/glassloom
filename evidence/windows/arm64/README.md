# Windows 11 ARM64 in UTM

We ran the [0.3 D3D11 readback tests](../../../crates/glassloom/tests/d3d11.rs) as native ARM64 code on Windows 11 Pro 26H2 build 26300.9457. UTM 5.0.9 exposed a Red Hat VirtIO GPU 3D controller and Microsoft WARP. The [environment report](environment.json) identifies the compiler, package, shader and adapter. The PowerShell probe ran under AMD64 emulation. The Rust binary reported `aarch64` on both paths.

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

The archive includes all static crops and a digest of every PNG for [VirtIO](virtio/sha256.json) and [WARP](warp/sha256.json). The six larger motion sheets per backend stay local with their measured summaries in Git. Regenerate them with the steps above. Live window presentation, resizing, DPI changes, native accessibility and physical touch still require separate desktop tests.
