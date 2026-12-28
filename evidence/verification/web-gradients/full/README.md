# Full angular gradient cost

On December 29, 2026, we replayed the [Web painter](../../../../ports/web/drawing.mjs) from `4f8bcfbf9` alongside the revised painter on an M2 Max running macOS 27.3.1 (26C91). Each [browser run](../../../../site/scripts/test-gradient-cost.mjs) checked all four channels of **12,298,897 pixels across 2,608 rasters**. Chromium 161, Firefox 162 and WebKit 27.2 each matched the previous renderer byte for byte on both runs.

## Measured time

Median milliseconds per 1280 × 720 output at 1×. All cases start at 45° with the center at (0.25, 0.75). The 240° sweep is a control for the [previous partial sweep change](../cost/README.md).

| Browser | Sweep | [First run](first.jsonl) | [Repeat](repeat.jsonl) |
| --- | ---: | ---: | ---: |
| Chromium | 360° | 20.7 → 9.8 | 21.4 → 9.9 |
| Firefox | 360° | 33 → 12 | 34 → 12 |
| WebKit | 360° | 23 → 8 | 23 → 8 |
| Chromium | 240° | 14.7 → 14.6 | 14.6 → 14.5 |
| Firefox | 240° | 21 → 19 | 21 → 20 |
| WebKit | 240° | 13 → 13 | 13 → 13 |

Full turns took **52.7–65.2% less time** at 1×. At 2× the 640 × 360 CSS px test produced the same number of output pixels and took 9.3–9.4 ms in Chromium, 11–12 ms in Firefox and 7 ms in WebKit. Each headless browser alternated the order of the two versions over 16 pairs, discarded five warmup pairs and retained eleven. Each timed draw includes image allocation and CPU rasterization with an existing color ramp and a warm lookup table. The reports include a smaller 160 × 112 test at 32 draws per batch.

These measurements exclude upload, composition, input and presentation latency. The [1× seam differences against SwiftUI](../seam/README.md#swiftui-measurements) remain open. The browser timers have limited precision, particularly for the smaller differences between partial sweeps.

## How the renderer keeps the same colors

For a full turn with a start angle between −360° and 360°, most pixels need only the nearest of 2,048 color intervals. The painter folds the vector into the first octant, looks up the angle of its slope and restores the original quadrant. The 257-entry table uses 2,056 bytes of doubles and is created once on demand.

On slopes from 0 to 1, the absolute second derivative of arctangent is at most 1. Linear interpolation over a segment of width 1/256 therefore has a maximum error of 1/(8 × 256²) radians. In color intervals that is less than 0.00063. The lookup is used only when the interpolated value is more than 0.001 intervals from a rounding boundary. Ambiguous pixels, the center and the endpoint blend use the original angle calculation.

The browser comparison adds 1,200 full turns to the previous 1,408 cases. It covers moving centers, wrapped starts, both sides of the seam, repeated stops, transparent endpoints, tiny and partial sweeps, and six scales from 1× to 3×. A [separate Node test](boundaries.mjs) on Node 26.15.1 alternates black and white at every ramp stop. It samples all 2,048 rounding boundaries at five offsets in eight orientations using a one-pixel image buffer. All 81,920 pixels matched.

## Reproduce

Install [the browser test dependencies](../README.md#reproduce) and run these commands from the project root.

```sh
mkdir -p target/gradient-before-full
git show 4f8bcfbf9:ports/web/drawing.mjs > target/gradient-before-full/drawing.mjs
node site/scripts/test-gradient-cost.mjs --full target/gradient-before-full ports/web
node evidence/verification/web-gradients/full/boundaries.mjs target/gradient-before-full ports/web
node site/scripts/test-gradient-sampling.mjs ports/web
```
