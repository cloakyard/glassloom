# Standalone GPUI 0.3 on native Metal

On December 30, 2026 the standalone Apple renderer passed 23 library tests with Metal API Validation enabled. The macOS window backend also built with the locked dependencies. The six offscreen PNGs matched the [wgpu Metal captures](metal/) byte for byte. Across 92,160 pixels the largest absolute difference in any RGBA channel was zero.

The test ran on an Apple M2 Max with macOS 27.3.1 (26C91), Xcode 27.3 (27C47), Rust 1.101.0 and Naga 31.0.1. The [registry checksum and revision](results.json) identify the original release. Input consisted of programmatic scene updates.

## What the test covers

- The [native encoder](../../../patches/upstream/native-metal.patch) ends a render pass before a backdrop read, copies its color, then continues with that color and fresh depth. It limits opaque draws to the current paint interval. The [glass pass](../../../patches/upstream/native_glass.rs) uses the shared WGSL shader translated to Metal and the same 28 material values as the portable renderer.
- The [moving stripes](../../../patches/upstream/glass_test.rs) shift nine pixels and return. The green rectangle touches the lens or covers half of it. Removing the upper bound of the opaque prepass in a disposable build caused the comparison to fail at (138, 29), where blue fell from 103 to 98. Restoring the boundary passed.
- The [nested lens test](../../../patches/upstream/native_cases.rs) clips a second lens, measures opacity at 0%, 50% and 100%, checks opaque paint outside the clip, and resizes from 160 × 96 to 211 × 113 pixels and back. Each size must show more than 500 changed pixels under the second lens. Half opacity must match the midpoint within three levels per channel. Restoring the original size must reproduce the first image exactly.

## Repeat on a Metal Mac

Run from the checkout with stable Rust, Xcode and Naga on the path.

```sh
out="$(mktemp -d)"
MTL_DEBUG_LAYER=1 GLASSLOOM_CAPTURE_DIR="$out" \
  python3 scripts/check-gpui --native-metal --version 0.3.0 &&
  diff -rq evidence/installation/upstream-0.3.0/metal "$out"
```

The final comparison checks byte identity against this Mac. The renderer tests allow small channel differences between devices.

## Limits

This opt-in port reads the full drawable for each lens, generates its mipmaps and compiles the glass shader on first use. Its cost on a live display is unmeasured. The measurements cover the Metal encoder shared with the window path. Window presentation, input, accessibility, adaptive label blending, lifted controls, SwiftUI appearance and the Windows backend still need separate checks before changing the shipping dependency.
