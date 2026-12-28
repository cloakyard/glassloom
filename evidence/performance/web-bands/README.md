# Moving two glass controls over one picture

A toolbar and a bottom dock move toward each other over a 390 × 740 canvas. Each advances from 0 to 12 pixels in two-pixel steps, then reverses. A second case moves two sidebars inward by two pixels on a 741 × 389 canvas. The artwork stays fixed during each movement.

| Requested source pixels | [Before](before.jsonl) | [After](after.jsonl) | Reduction |
| --- | ---: | ---: | ---: |
| Toolbar and dock, 12 frames | 430,848 | 10,298 | 97.6% |
| Left and right sidebars, first step | 68,646 | 10,283 | 85.0% |

Both renderers made two upload calls on the toolbar's first step and none on the following eleven frames. Previously they made two calls per step on the way in, twelve in total. These are requested areas and call counts. Browser copies, GPU time and display latency were not measured.

## What changed

The [snapshot planner](../../../ports/web/glass.mjs) keeps the valid part of each band and advances both leading edges together. It budgets two new strips in total. When both bands advance, the strips must cost at most half the area of a fresh pair. Crossing the gap, requiring too many strips or changing artwork invalidates this shortcut. A moving video source still needs fresh art for each changed frame.

## Check the result

The [overlay replay](../../../site/scripts/test-overlay-consumer.mjs) compared every output pixel to a fresh full repaint across 189 WebGPU and 194 WebGL 2 frames per package. The runs used Chromium 161 with SwiftShader on macOS 27.3.1. The [full consumer report](../../web/consumer.json) includes the same checks for the extracted package. The other browser runs exercise the consumers supported there.

The baseline used the Web switch change at `101bfe5f6`. The second package also contained the new planner. Both used the same trajectory and full-repaint comparisons. The baseline was captured before adding the stricter upload limits. Each `pairedMotion` entry holds the number of uploads and their summed area for one frame. `sideStrips` is the area for the first sidebar step.

With site dependencies and Playwright browsers installed, run the planner tests and the full package replay from the root. The latter refreshes the consumer report.

```sh
node --test site/scripts/test-moving-bands.mjs
node site/scripts/test-web-consumer.mjs --write
```
