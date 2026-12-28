# Angular gradients during motion

On December 29, 2026, we compared the [original Web fills](../results.json) and [revised package](results.json) on an M2 Max running macOS 27.3.1 (26C91). Headless Chromium 161 used SwiftShader with WebGPU, Firefox 162 used WebGL 2 and WebKit 27.2 used WebGPU. Both runs used the [same board and input sequence](../README.md#input-and-redraws), including keyboard, programmatic selection and simulated touch, with light and dark appearances at 1× and 2×.

The [Web renderer](../../../../ports/web/drawing.mjs) takes four samples near the center and the ray where the endpoint colors meet. At 1× each sample covers one quadrant. The renderer weights the color samples by alpha to avoid fringes on transparent stops. The offsets shrink as density approaches 2×. At 2× and above the renderer samples the center only. Angle wrapping now avoids a floating-point remainder for ordinary turns.

## SwiftUI measurements

The reference is the 2× [SwiftUI board](../../../../reference/interaction/GradientReference.swift) on the same Mac, with a key window and standard motion, contrast and transparency. The first three rows use the existing thresholds and duplicate each 1× Web pixel on the 2× reference grid. The last row compares that Web pixel to the mean of the four SwiftUI samples it covers. Both comparisons measure absolute differences in sRGB channel levels from 0 to 255.

| Worst 1× angular result | Before | After |
| --- | ---: | ---: |
| Peak error on the reference grid | 221 | 166 |
| Samples above 60 levels in one tile | 105 | 95 |
| Opaque tile mean error | 1.040 | 1.054 |
| Peak error against [pixel area averages](coverage.json) | 110.00 | 28.75 |

The larger mean in the third row reflects a tradeoff. A single color covering opposite sides of a sharp edge can differ from both native samples. Within 2 pt of the center, the worst count of samples above 60 levels grew from three to four. Outside this disk every such sample was within 0.717 pt of the seam. These discrepancies remain visible in the results. All 54 captures at 2× matched the original PNG hashes. At 1× the unfiltered board changed only inside the angular tiles.

## Sampling and time

The [motion test](../../../../site/scripts/test-gradient-sampling.mjs) varies the angle and center together over 49 steps, for full and partial turns with opaque and translucent stops. Each frame uses the mean of the original 2× Web pixels as its target at 1×. The test measures the root mean square difference between successive changes in the observed and target channels. Each browser produced the same scores.

| Sweep | Opaque before → after | Translucent before → after |
| --- | ---: | ---: |
| 240° | 3.885 → 0.452 | 1.455 → 0.371 |
| 360° | 4.561 → 0.490 | 1.686 → 0.363 |

Across the motion and angle wrap checks, 2,774,580 full-density pixels per browser matched the previous renderer exactly. These sequences test sampling consistency. Continuous motion against SwiftUI, physical input and display timing remain open.

The [paired timings](motion.jsonl) record milliseconds per partial sweep at an off-center origin. The test alternates the order of the two versions. It discards five warmup pairs and reports the median of eleven more. Each measurement includes the image allocation and rasterization, with the color ramp already available. The drawing board replay ran concurrently.

| Browser | 160 × 112 at 1× | 160 × 112 at 2× | 1280 × 720 at 1× |
| --- | ---: | ---: | ---: |
| Chromium | 0.756 → 0.519 | 3.038 → 1.775 | 38.7 → 25.8 |
| Firefox | 1.000 → 0.750 | 4.125 → 2.875 | 51 → 37 |
| WebKit | 0.625 → 0.531 | 2.375 → 1.875 | 31 → 26 |

The largest uncached raster still exceeds a 60 Hz frame budget in every browser. Upload, composition and presentation are separate costs.

## Reproduce

Use the [browser setup](../README.md#reproduce) from the repository root. The standalone test without a baseline checks motion accuracy, transparent stops, zero sweep and fractional scales. A second directory containing the previous drawing module adds pixel comparisons and paired timings.

```sh
mkdir -p target/gradient-before
git show eccc1344e:ports/web/drawing.mjs > target/gradient-before/drawing.mjs
node site/scripts/test-gradient-sampling.mjs ports/web
node site/scripts/test-gradient-sampling.mjs ports/web target/gradient-before
```

For the native comparisons, run the [board replay](../../../../site/scripts/test-gradient-parity.mjs) separately with the site and package from `eccc1344e` and with the revised renderer. Keep the 108 PNGs and `results.json` together in each report directory. Pass those directories to the [coverage check](coverage.py). Use `--reference` to specify a fresh SwiftUI capture in place of the archived board.

```sh
python3 evidence/verification/web-gradients/seam/coverage.py target/before-report target/after-report
```
