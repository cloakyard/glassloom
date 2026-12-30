# Standalone GPUI 0.3 on native Metal

On December 30, 2026 the standalone Apple renderer passed 57 library tests with Metal API Validation enabled. The macOS window backend also built with the locked dependencies. The six offscreen PNGs matched the [wgpu Metal captures](metal/) byte for byte. Across 92,160 pixels the largest absolute difference in any RGBA channel was zero.

The test ran on an Apple M2 Max with macOS 27.3.1 (26C91), Xcode 27.3 (27C47), Rust 1.101.0 and Naga 31.0.1. The [registry checksum and revision](results.json) identify the original release. Input consisted of programmatic scene updates.

## What the test covers

- The [native encoder](../../../patches/upstream/native-metal.patch) ends a render pass before a backdrop read, copies its color, then continues with that color and fresh depth. It limits opaque draws to the current paint interval. The [glass pass](../../../patches/upstream/native_glass.rs) uses the shared WGSL shader translated to Metal and the same 28 material values as the portable renderer.
- The [moving stripes](../../../patches/upstream/glass_test.rs) shift nine pixels and return. The green rectangle touches the lens or covers half of it. Removing the upper bound of the opaque prepass in a disposable build caused the comparison to fail at (138, 29), where blue fell from 103 to 98. Restoring the boundary passed.
- The [nested lens test](../../../patches/upstream/native_cases.rs) clips a second lens, measures opacity at 0%, 50% and 100%, checks opaque paint outside the clip, and resizes from 160 × 96 to 211 × 113 pixels and back. Each size must show more than 500 changed pixels under the second lens. Half opacity must match the midpoint within three levels per channel. Restoring the original size must reproduce the first image exactly.

## Copy and mip cost

The [shared Metal and D3D11 planner](../../../patches/glass_region.rs) groups independent lenses within a paint batch. The native port keeps the mip grid aligned to the drawable, moves the shader and material center into the same local coordinates, and copies only the texels inside the filter footprint. It retains up to four textures per renderer with a combined base area bounded by one drawable. On odd axes, the mip grid may still span the full drawable to preserve texel positions.

The [eleven frame comparisons](native-metal-copies.csv) covered 5,716,738 pixels, with at most one level of change per channel against a forced full copy per lens. The scenes included moving stripes, fractional placement, two rows of regular lenses, mixed strengths, clipping, overlap, inactive glass, contrast and a return to the original viewport. Halving the shader's crop origin in a disposable build made the first comparison fail by 255 levels. Restoring the origin passed.

| Eight lenses | Copies | Base pixels copied | Mip texels generated | Median GPU, µs | p95 GPU, µs |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1024 × 576 regular, step 0 | 8 → 2 | 4,718,592 → 115,456 | 1,566,720 → 60,480 | 1,332.5 → 351.9 | 1,398.2 → 385.5 |
| 1024 × 576 mixed, step 5 | 8 → 7 | 4,718,592 → 131,806 | 1,566,720 → 76,320 | 1,257.1 → 972.1 | 1,347.3 → 1,035.4 |
| 1023 × 577 mixed, step 9 | 8 → 8 | 4,722,168 → 256,222 | 1,562,400 → 1,346,616 | 1,329.9 → 1,117.3 | 1,444.1 → 1,314.1 |

The [GPU samples](native-metal-gpu.csv) compare full and cropped copies in the same test binary. Each of three runs discarded eight warm-up pairs per scene and timed 64 pairs in alternating order, waiting for each command buffer to finish. The table pools 192 samples per path per scene and uses nearest-rank p95. Cropped copies took less GPU time in 192, 192 and 186 pairs respectively. The medians fell by 73.6%, 22.7% and 16.0%. Copy counts describe encoded work. Actual memory traffic was unmeasured. GPU timestamps cover offscreen render and blit work. They exclude CPU planning, shader compilation, readback and presentation. System load and clock rates were uncontrolled.

## Repeat on a Metal Mac

Run from the checkout with stable Rust, Xcode and Naga on the path.

```sh
out="$(mktemp -d)"
MTL_DEBUG_LAYER=1 GLASSLOOM_CAPTURE_DIR="$out" \
  python3 scripts/check-gpui --native-metal --version 0.3.0 &&
  diff -rq evidence/installation/upstream-0.3.0/metal "$out"
```

The final comparison checks byte identity against this Mac. The renderer tests allow small channel differences between devices.

For timings, run separately with Metal API Validation disabled. Each invocation writes one 192-pair CSV. Use an absolute destination because the test executes in a temporary checkout.

```sh
mkdir -p target
GLASSLOOM_METAL_PROFILE="$PWD/target/native-metal.csv" RUST_TEST_NOCAPTURE=1 \
  python3 scripts/check-gpui --native-metal --version 0.3.0
```

## Limits

This opt-in port compiles the glass shader on first use. Its cost on a live display is unmeasured. The measurements cover the Metal encoder shared with the window path. Window presentation, input, accessibility, adaptive label blending, lifted controls, SwiftUI appearance and the Windows backend still need separate checks before changing the shipping dependency.
