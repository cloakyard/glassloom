# Web linear and radial gradient cost

On December 29, 2026, the [drawing comparison](../../../../site/scripts/test-drawing-cost.mjs) ran in headless Chromium 161, Firefox 162 and WebKit 27.2 on an M2 Max running macOS 27.3.1 (26C91). It passed the same scripted gradient parameters to the [Web painter](../../../../ports/web/drawing.mjs) from `4850d109f` and the revised painter. Every browser matched all four channels on 24,324,620 pixels in each of three runs.

| Gradient | Rasters | Matching pixels per browser per run |
| --- | ---: | ---: |
| Linear | 1,482 | 12,976,926 |
| Radial | 1,300 | 11,347,694 |

The comparison includes reversing a direction, changing the center and crossing equal radii. Six scales from 1× to 3× cover one-pixel axes, fractional dimensions, extreme coordinates, translucent stops and a palette that alternates black and white at every ramp entry.

## Timing

Each pair gives the previous and revised median milliseconds for one 1280 × 720 output at 1×. Horizontal linear fills took 92.4–96.7% less time and vertical fills took 87.5–97.7% less across measurable pairs. Diagonal fills took 12.5–75% less. Radial results varied. Firefox’s large ring took 2 ms longer on the first run and 3 ms less on each repeat. Its smaller 2× ring also slowed on the third run.

| Browser | Fill | [First](first.jsonl) | [Repeat](repeat.jsonl) | [Third](third.jsonl) |
| --- | --- | ---: | ---: | ---: |
| Chromium | horizontal | 4.6 → 0.325 | 4.6 → 0.35 | 4.6 → 0.3 |
| Chromium | vertical | 4.625 → 0.55 | 4.6 → 0.575 | 4.625 → 0.55 |
| Chromium | diagonal | 4.6 → 2 | 4.7 → 2 | 4.6 → 2 |
| Chromium | disk | 16.1 → 13.2 | 15.9 → 13.1 | 16.1 → 13.3 |
| Chromium | ring | 16.2 → 13.3 | 16 → 13.3 | 16.1 → 14.2 |
| Firefox | horizontal | 17.75 → 0.75 | 7.5 → 0.25 | 11.25 → 0.75 |
| Firefox | vertical | 11 → 0.25 | 7.5 → 0.5 | 9.25 → 0.5 |
| Firefox | diagonal | 11 → 8 | 8 → 6 | 8 → 7 |
| Firefox | disk | 15 → 13 | 13 → 11 | 19 → 19 |
| Firefox | ring | 17 → 19 | 14 → 11 | 16 → 13 |
| WebKit | horizontal | 4 → 0.25 | 4 → 0.25 | 4 → 0.25 |
| WebKit | vertical | 4 → 0.25 | 4 → &lt;0.25 | 4 → 0.25 |
| WebKit | diagonal | 4 → 1 | 4 → 1 | 4 → 1 |
| WebKit | disk | 15 → 11 | 16 → 12 | 16 → 11 |
| WebKit | ring | 16 → 11 | 16 → 12 | 15 → 11 |

Each browser warmed all five geometries and then alternated the order of both versions for 16 pairs per case. We discarded the first five pairs. Large horizontal and vertical fills used batches of four. The other large fills ran once per sample. The raw reports include 160 × 112 CSS px tiles at 2× in batches of 24. A zero in the raw data means the browser clock did not advance during that batch. We show the unresolved four-draw median as &lt;0.25 ms per draw and exclude it from the percentage range.

These measurements include image allocation and CPU rasterization with a prepared ramp. Other development and simulator work ran on the same machine. The second and third browser runs briefly overlapped. Timing variation was largest in Firefox. The tests leave GPU upload, presentation, physical device performance and agreement with SwiftUI unmeasured.

## What changed

A horizontal fill computes one row and copies the painted rows in doubling blocks. A vertical fill computes one color per row. Diagonal and radial gradients reuse horizontal coordinates in an eight-byte-per-column buffer. Outside both radii, a row uses one endpoint color. Inside those rows the painter keeps the original distance and color calculations. Angular fills are unchanged.

## Reproduce

Install the [browser test dependencies](../README.md#reproduce), then run from the repository root.

```sh
mkdir -p target/drawing-before
git show 4850d109f:ports/web/drawing.mjs > target/drawing-before/drawing.mjs
node site/scripts/test-drawing-cost.mjs target/drawing-before ports/web
```
