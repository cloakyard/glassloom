# Reusing a clean backdrop during motion

When a search bar shrinks and reverses, the renderer keeps clean artwork outside the current blur area. It drops those margins if any old paint survives there. For two distant glass bands, the shared [render plan](../../../ports/web/glass.mjs) joins the dirty region and advancing edge inside each band. A new source or larger texture allocation starts fresh.

## Results

On December 29, 2026 we replayed 25 poses per layout and appearance in Chromium 161.0.8219.4 on macOS 27.3.1, first on an M2 Max and then on SwiftShader. We used both WebGPU and WebGL 2. Each row shows the requested backdrop area for one backend across one run. Both adapters and both backends produced the same counts.

| Layout at 2× | Appearance | Earlier area in pixels | New area in pixels | Reduction | Copies in each run |
| --- | --- | ---: | ---: | ---: | ---: |
| 820 × 1180 | Light or dark | 998,175 | 876,756 | 12.2% | 11 |
| 390 × 844 | Light | 2,135,066 | 1,472,814 | 31.0% | 25 |
| 390 × 844 | Dark | 2,144,426 | 1,472,814 | 31.3% | 25 |

All 400 composited frames matched a full redraw. Each ordered sequence also matched the previous build on the same backend and adapter. Compare [Apple before](before/metal.json) and [after](after/metal.json), and [software before](before/software.json) and [after](after/software.json). The [packaged consumer](../../web/consumer.json) separately checked 192 WebGPU and 197 WebGL 2 frames. Repair of two changing bands requested 20,320 pixels compared with 84,844 for cold uploads.

These are transfer requests on desktop browser viewports. GPU completion time, motion-to-display latency, phone power and physical touch performance remain unmeasured here.

## Repeat with the current Web build

Install the site dependencies and Chromium. From the repository root, run the commands below. The Apple GPU run requires a Metal adapter.

```sh
scratch=$(mktemp -d)
node ports/web/build.mjs "$scratch/app"
node --test site/scripts/test-moving-bands.mjs
node site/scripts/measure-coast.mjs "$scratch/app" --apple-gpu
node site/scripts/measure-coast.mjs "$scratch/app"
```

The preceding build and measurement script came from `a2bd12358`. The current test tightens the pixel and copy limits, so use the matching script when reproducing the previous run.
