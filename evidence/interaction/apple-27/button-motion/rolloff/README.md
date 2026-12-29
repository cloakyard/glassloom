# A softer reflection on moving button rims

At the first turn of a rounded button, the reflection was visibly brighter than SwiftUI. In light mode, the straight part also followed fine stripes too closely. The [shared button shader](../../../../../shaders/glass.wgsl) now fades the outer reflection as the surface turns. The light crest reflects a more diffuse color while the inner halo stays visible. The correction follows the surface normal, needs no further backdrop reads and fades out at Clear and Frosted.

## What changed

On December 29, 2026 we replayed a stationary 92 × 28 pt capsule at 2×. Light uses strength 0.35 and dark uses 0.5. The [earlier recordings](../../../button/scroll/) on macOS 27.2.1 (26B131) contribute 2,021 positions across ten runs. They include 60 and 120 Hz wheel sweeps over stripes, a wheel and a drag over the camera photo, and a wheel over brick. The [newer study](../README.md) on macOS 27.3.1 (26C91) adds the same 1,387 offsets seen by both live windows over four stripe sweeps. Both sets use SwiftUI. These are grayscale backdrops used during refinement.

The [comparison](../../../../../scripts/compare-button-rims.py) registers each image using the exposed chart. It measures absolute RGB differences per channel on a 0–255 scale in the inner 2 pt, splitting straight edges from rounded ends. Change measures the difference between the two renderers' changes on consecutive one-point moves, including reversals. Each run gets equal weight. There are 3,408 matched positions and 3,176 adjacent pairs per renderer.

| Renderer | Whole rim before → after | Rounded ends | Change |
| --- | ---: | ---: | ---: |
| [Metal on M2 Max](metal.json) | 9.345 → 8.259 | 9.775 → 8.430 | 3.030 → 2.910 |
| [WebGPU on SwiftShader](webgpu.json) | 9.345 → 8.258 | 9.779 → 8.425 | 3.030 → 2.911 |
| [WebGL 2 on SwiftShader](webgl.json) | 9.347 → 8.259 | 9.770 → 8.424 | 3.032 → 2.912 |
| [D3D11 WARP](warp/review.json) | 9.346 → 8.260 | 9.758 → 8.425 | 3.031 → 2.912 |

Mean rim and rounded-end errors fell on every run. The dark straight edge stayed unchanged on Metal. The dark camera drag still scored 10.039 on Metal. Some individual change errors rose by up to 0.003. This comparison covers visual response at known positions. Live presentation time, saturated backdrops, press and drag of the control itself, and physical touch remain separate checks.

## Renderer checks

- On macOS 27.3.1 the Metal replay used the GPUI build's stitched shader. SHA-256 changed from `9f730d9d0c8488e5021d773c906f4c820a7b1115fe1634c0bf7e71182d9b5c6e` to `64c2c0a20fa776a3be37412627cca110dee38099a7d9d13a5725c92b0b51878b`. A concurrent replay hit a GPU timeout. An isolated run with API validation passed all six ordered travel cases, 264 draws apiece. The separate live window check found zero idle redraws in all four configurations. The timeout's cause is unresolved.
- [Chromium 161.0.8219.4](browsers.json) ran both APIs on SwiftShader and Apple M2 Max. In each case all 966 control renders matched the full pipeline byte for byte. The comparison skips the standalone surface specialization, which omits button shading. The earlier Web module was `glassloom-6548ccd43a96853a` and the revised one is `glassloom-cd2cf9068a881c56`.
- On [Windows 11 ARM64 build 26300](warp/receipt.json) in UTM a standalone ARM64 probe compiled the production HLSL with D3DCompile and ran it on D3D11 WARP at feature level 11_0. The comparison uses the [earlier WARP crops](../../../button/scroll/reflection/warp/) and the [new readbacks](warp/results.json). The new probe sampled a full viewport with culling disabled. A preliminary run with default culling returned unchanged input and was discarded. This is a software rasterizer check. GPUI input and hardware timing were outside its scope.
- A separate HLSL pull-sheet replay via glslang 16.7.0 and SPIR-V on Metal returned the wrong outer band. Expanding three fixed samples before HLSL generation restored both appearances. All 16 native WARP readbacks then passed the same checks. The opposing ramps each measured RGB deltas of 62, 44, 27 at 1× and 66, 45, 25 at 2×. The [Rust regression](../../../../../crates/glassloom/tests/d3d11.rs) passed an ARM64 cross-compilation check. Native execution of that Rust test is pending in Windows CI.

### Windows and Ubuntu side by side

After Windows shut down, [Ubuntu ARM64](vulkan/receipt.json) ran the same 982 inputs in UTM. The probe used the production WGSL with wgpu-py 0.33.0 and Mesa 26.2.4 software Vulkan (llvmpipe, LLVM 22.1.8). It loaded four host-filtered mip levels over the original. Windows generated mips in D3D11. Neither probe measured a live swap chain.

The [Ubuntu motion scores](vulkan/results.json) passed all ten SwiftUI runs. Both guests matched the two pull-sheet deltas in both ramp directions. Over 966 matched button frames the [largest frame-mean rim difference](guests.json) was 1.1052 RGB levels out of 255, at offset 349 on dark stripes. The two guest renderers differ most at that transition. This value averages the rim in that frame and does not bound each individual pixel.

## Repeat the comparison

Run the following in the checkout with the browser dependencies, NumPy and Pillow installed. The [guest check](guests.py) verifies both sets of archived crops against SwiftUI, then compares the two renderers directly. The browser check requires Chromium. Omit the hardware run away from Apple Silicon.

```sh
study=evidence/interaction/apple-27/button-motion/rolloff
python3 "$study/guests.py"
python3 scripts/verify-web-buttons.py target/buttons
python3 scripts/verify-web-buttons.py target/buttons-apple --apple-gpu
python3 scripts/compare-button-rims.py evidence/interaction/button/scroll/reflection/warp \
  "$study/warp" --output target/windows-rims.json
cmp "$study/warp/review.json" target/windows-rims.json
```

For Metal, run `./scripts/replay-metal` in separate checkouts of `cda3dc74c` and the current revision. Pass the two absolute `target/metal-motion` directories to `scripts/compare-button-rims.py` in that order, with `--output target/metal-rims.json`. New Metal, WARP, portable shader and Web runs enforce [per-scene error limits](../../../../../scripts/button_optics.py). Older recorded receipts retain their original face and side fields.
