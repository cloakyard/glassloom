# Scrolling and overlapping glass on an Apple M2 Max

On December 28, 2026, headless Chromium 161.0.8219.4 ran the [motion fixtures](../../../../site/scripts/web-motion.mjs) twice on macOS 27.3.1 (26C91). The WebGPU renderer reported an Apple `metal-3` adapter with `isFallbackAdapter` false. The WebGL 2 canvas reported ANGLE Metal on Apple M2 Max. Both runs produced identical [scores and RGB hashes](results.json).

The captures loaded source modules directly. The original six modules and WGSL shader matched the [ZIP study](../README.md) build `glassloom-10ab0f2a849e792b`. After [reducing renderer state changes](../render-state/README.md), a repeat with `glassloom-a1dffd8a5087349b` changed only the two renderer source hashes in the report. All 20 RGB hashes and the SwiftUI scores stayed identical. Recovery and timing in the ZIP study describe the earlier build.

On December 29 we repeated both hardware paths on the same Mac with the current Web renderers and the markers for [Linux shader generation](../../../../scripts/ordinary_shader.py). Only four source hashes changed relative to the archived report. All 20 RGB hashes, motion measurements and layer scores matched exactly. The markers leave the Web touch and magnification branches intact.

On December 30 the [new lens masks](../../../verification/glass-shape-masks/README.md) and material update changed four source hashes. The same Chromium version on the M2 Max reproduced all 20 RGB hashes and the full motion and paint-order reports. Separately, the [button replay](../../../../scripts/verify-web-buttons.py) compared the specialized controls shader with the full pipeline. Each of WebGPU and WebGL 2 matched all 966 button frames. These are pixel checks. Presentation timing still requires a separate run.

## Scroll and return

The browser moved a raster page and a photograph in 1 pt steps behind two glass buttons at 2×. Each of the four sequences included the starting pose, 64 steps out and 64 steps back. Every reverse frame matched its outward counterpart before compression. The [SwiftUI recording](../../../../docs/research.md#scrolling-text-photographs-and-separate-groups) on macOS 27.2.1 supplied 506 matched steps and 500 adjacent pairs per backend. A gap in the recording contributes no frame-to-frame score.

Both APIs produced the following mean absolute RGB errors out of 255, rounded to three decimals. The previous face column compares the preceding browser pose with the next recorded SwiftUI frame on adjacent steps.

| Content | Appearance | Steps | Adjacent | Face | Previous face | Rim | Highlight |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Photo | Light | 126 | 124 | 5.693 | 8.446 | 9.348 | 11.070 |
| Photo | Dark | 128 | 128 | 7.495 | 9.363 | 8.213 | 10.525 |
| Text | Light | 127 | 126 | 2.835 | 6.210 | 8.256 | 4.667 |
| Text | Dark | 125 | 122 | 3.992 | 8.540 | 6.712 | 9.017 |

## Order, clipping and scale

The [overlap comparison](../../../../scripts/toolbar_layers.py) used three photographs at three offsets, in both appearances with shadows off and on. Reversing the paint order changed the crossing rim in the same direction as the SwiftUI reference. The lowest order correlation was 0.836 against a minimum of 0.5. The largest mean overlap error across a photograph’s three offsets was 9.595/255 against a limit of 17. The largest per-frame mean difference between APIs across all measured regions was 0.001/255 after rounding.

At 1×, 1.25×, 1.5× and 2×, a separate four-layer stack matched all three full redraws on each backend. All 24 comparisons passed per run. An empty stack preserved the source, a clipped layer changed only its permitted region and the return restored the original pixels. These scales vary raster dimensions on one GPU.

## Reproduce

Use the [measurement dependencies](../../../../docs/integration.md) and the site's Playwright Chromium installation. From the repository root, check the saved scores, adapter identities, atlas inventory and renderer hashes with the first command. Use the second on an Apple silicon Mac to repeat the full pixel comparison. Append `--write` to that command to replace only this compact report.

```sh
python3 scripts/verify-web-motion.py --apple-gpu
python3 scripts/verify-web-motion.py --apple-gpu --capture
```

The report retains SHA-256 hashes of the decoded RGB bytes of ten PNG atlases per API. Recomputing the scores from pixels requires a live capture. The [SwiftShader archive](../../motion/results.json) remains separate. These scripted canvas readbacks leave display timing, touch latency, other GPUs and mobile browsers open.
