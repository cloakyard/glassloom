# Readable labels while Web material layers change

On December 30, 2026, all 854 palette checks passed in the [packaged surface replay](../../../site/scripts/test-adaptive-material.mjs) on macOS 27.3.1 (26C91). Playwright used scripted focus, layer swaps and application appearance settings. The [captured output](results.txt) includes the browser versions and Apple adapter identities.

| Browser | Rendering paths | Checks |
| --- | --- | ---: |
| Chromium 161.0.8219.4 | WebGPU and WebGL 2 on the Apple M2 Max | 244 |
| Chromium 161.0.8219.4 | WebGPU and WebGL 2 with SwiftShader requested | 244 |
| Chromium 161.0.8219.4, Firefox 162.0.1, WebKit 27.2 | Both GPU APIs disabled on the surface | 366 |

## The gap between two frames

Replacing the layer array hides the old canvas immediately. With the previous surface code from `db699b0a6`, the first plate retained a transparent background, 92% white primary ink and 82% white secondary ink during that interval on both Chromium GPU paths. With opaque rendering, all three engines kept the Ultra thin palette after a switch to Thin. The [failure samples](before.txt) show the first mismatch on each path.

The [surface](../../../ports/web/surface.mjs) now puts the last presented host appearance and contrast setting on removed and retained plates, then applies the incoming material stack in order. Each [palette](../../../ports/web/material.mjs) checks that it still owns the element before skipping a write. This matters when the same two plates trade places twice before a paint. A disabled or unmeasured plate also keeps a solid backing while a sibling continues drawing.

The replay places two standard materials over black and white. It checks all five thicknesses with protected text, light and dark appearance, and standard and increased contrast. Each path checks the computed face and both ink colors, visibility of the shared canvas, removal of adaptive tone and preservation of focus. Checks include a disabled plate, a zero-width plate, an inert layout choice, removal, reattachment and teardown. Live runs also require both local tones to return.

These are synchronous DOM checks. The [moving text study](../material-motion/README.md) measures rendered contrast separately. Physical input, system preference delivery, presentation timing and live Firefox and WebKit output remain unverified here. The [SwiftUI comparison](../material-contrast/README.md) still shows differences in transition widths and stripe visibility.

## Repeat

With the site dependencies and Playwright browsers installed, run the first command from the repository root. Run the second on an Apple silicon Mac to check the physical GPU.

```sh
node site/scripts/test-adaptive-material.mjs
node site/scripts/test-adaptive-material.mjs --apple-gpu
```

## Moving text after the change

A separate replay of [the moving backdrop study](../material-motion/README.md) on this same package captured 128 WebGPU and 128 WebGL 2 frames on the M2 Max. In [2,560 protected labels](apple/results.json) the lowest live contrast was 4.6299∶1 and the lowest solid contrast was 4.5823∶1. The graded counts and minima matched the [earlier Apple report](../material-motion/apple/results.json) exactly. These frames exercise ongoing motion and emulated preference changes. The layer swaps above are checked separately.

```sh
python3 scripts/verify-material-motion.py --apple-gpu --folder evidence/verification/material-handoff/apple
```
