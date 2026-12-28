# Partial angular gradient cost

The [Web painter](../../../../ports/web/drawing.mjs) reuses the normalized horizontal coordinate of each column. In the gap of a partial sweep, it tests whether a pixel is safely inside a constant color region by projecting it along and across the seam. Those pixels skip the angle calculation. The seam blend, center and uncertain boundaries still use the [original sampling rule](../seam/README.md). The coordinate buffer uses eight bytes per output column, or 10 KiB at 1280 pixels.

## Pixel checks

On December 29, 2026, the [paired replay](../../../../site/scripts/test-gradient-cost.mjs) compared revision `937f24b8d` and the new module on an M2 Max with macOS 27.3.1 (26C91). In each run and browser all four channels matched across **1,408 frames and 5,943,412 pixels**. The checks include six scales from 1× through 3×, one-pixel dimensions, transparent endpoints, duplicate stops, wrapped angles and centers outside the frame. Each palette also has a 180-step sequence with a moving center, origin angle and sweep. The offline test uses scripted arguments. Native seam and center differences from the [SwiftUI comparison](../seam/README.md#swiftui-measurements) remain open.

## CPU time

Median milliseconds per raster, including image allocation. Each run alternates evaluation order, skips five warmup pairs and measures eleven pairs. Each pair draws the two implementations separately. At 160 × 112 each measurement averages 32 draws. All larger cases use a single draw. The warm color ramp is shared across draws of a given version. Each case starts at 45° with its center at (0.25, 0.75).

| Headless browser | Output | Sweep | [First](first.jsonl) | [Repeat](repeat.jsonl) |
| --- | --- | --- | ---: | ---: |
| Chromium 161 | 1280 × 720 at 1× | 240° | 25.9 → 15.3 | 25.6 → 14.9 |
| Firefox 162 | 1280 × 720 at 1× | 240° | 43 → 24 | 38 → 22 |
| WebKit 27.2 | 1280 × 720 at 1× | 240° | 25 → 13 | 25 → 13 |
| Chromium 161 | 1280 × 720 at 1× | 360° | 23.7 → 22.4 | 23.4 → 22 |
| Firefox 162 | 1280 × 720 at 1× | 360° | 43 → 40 | 38 → 35 |
| WebKit 27.2 | 1280 × 720 at 1× | 360° | 24 → 24 | 24 → 23 |

The large partial sweep took 40.9–48.0% less time at 1×. At 2× the 640 × 360 CSS px partial sweep produced the same output dimensions and took 41.7–52.2% less time. The savings depend on how much of the frame uses the endpoint colors. Full turns took 0–7.9% less time. All three browsers still exceeded 16.7 ms for full turns. The check excludes GPU upload, compositing and presentation.

## Reproduce

Install [the Web test dependencies](../README.md#reproduce). Run the following commands from the project root.

```sh
mkdir -p target/gradient-previous
git show 937f24b8d:ports/web/drawing.mjs > target/gradient-previous/drawing.mjs
node site/scripts/test-gradient-cost.mjs target/gradient-previous ports/web > target/gradient-cost.jsonl
node site/scripts/test-gradient-sampling.mjs ports/web
```

The first test records module hashes, frame and pixel counts, raw time samples and medians. The second checks the static and moving angular seam independently of the optimization.
