# Commands for a moving row of controls

On December 28, 2026, Chromium 161.0.8219.4 ran [the same sequence](../../../../site/scripts/measure-render-state.mjs) in headless mode on the M2 Max under macOS 27.3.1 and again with SwiftShader. Each frame used scripted geometry changes on a 512 × 232 canvas. The two builds differed only in [glass.mjs](../../../../ports/web/glass.mjs) and [webgl.mjs](../../../../ports/web/webgl.mjs).

**All 384 before-and-after frames matched byte for byte.** Each renderer produced 96 frames per adapter. We compared all RGBA bytes within each renderer and adapter. The [recorded command counts](results.json) matched between adapters. Each row below totals one adapter's 96 frames per API.

| Browser commands | Before | After |
| --- | ---: | ---: |
| WebGPU pipeline selections | 1,918 | 696 |
| WebGPU bind groups created | 252 | 186 |
| WebGPU uniform bytes | 25,760 | 20,416 |
| WebGPU draws | 1,918 | 1,918 |
| WebGL 2 program selections | 1,946 | 746 |
| WebGL 2 blend enables | 636 | 36 |
| WebGL 2 material writes after the first draw | 1,208 | 0 |
| WebGL 2 uniform buffer bytes | 17,288 | 17,288 |
| WebGL 2 draws | 2,231 | 2,231 |

The four sequences used a complete canvas and a transparent overlay, each for 12 frames. They cover 24 separated switches, 24 ordinary lenses with overlapping read regions, 24 translucent rails and a mixed stack. The stack promotes a rail to a glass lens without moving it, changes the filter depth, joins circles, returns to separate controls and moves lenses over retained artwork. The complete canvas also receives two consecutive empty frames.

WebGPU now selects a pipeline once per consecutive run in each pass. For the 24 switches this reduced 288 calls to 12 on each path. The ordinary lenses still require multiple passes and went from 288 to 264. A foreground rail needs just four geometry floats. Its first transition to glass still uploads the entire material.

WebGL 2 stages all changed uniform ranges before the first draw, including any background copy. The byte count is unchanged. Adjacent rails share one blend interval and restore the glass program before the next reader. Measuring API calls cannot establish GPU execution time, visible frame delivery, physical touch latency or a speedup over SwiftUI. The [moving SwiftUI comparison](../motion/README.md) checks the independent optical scores.

## Reproduce

With the site's Playwright dependencies installed, run the following from the repository root. The single-build form compares cached output with a fresh redraw every frame. Pass two module directories to compare a baseline with the update. Use the default for SwiftShader or add `--apple-gpu` to require Metal on Apple silicon.

```sh
work=$(mktemp -d)
node ports/web/build.mjs "$work/current"
node site/scripts/measure-render-state.mjs "$work"/current/glassloom-*
mkdir "$work/base"
git archive 5912322a6 LICENSE ports/web shaders/glass.wgsl crates/glassloom/src | tar -x -C "$work/base"
node "$work/base/ports/web/build.mjs" "$work/before"
cp ports/web/glass.mjs ports/web/webgl.mjs "$work/base/ports/web/"
node "$work/base/ports/web/build.mjs" "$work/after"
node site/scripts/measure-render-state.mjs "$work"/before/glassloom-* "$work"/after/glassloom-* --apple-gpu
```

## Packaged display replay

The [previous ZIP study](../display/README.md) and the repeat used the same M2 Max, macOS 27.3.1, 2× display, Chrome 159 and WebKit 27.2. The repeat used the extracted `6674c514f4e8` preview, module `glassloom-6c51160181dca8b9`. In [Chrome](display/chrome-validation.json) and [WebKit](display/webkit-validation.json) all 2,000 first frames after restoration and 600 keyed frames matched. Across 52 timing cases all 3,120 paints completed, with no extra paints or submissions on 1,664 idle callbacks.

The first two time columns show p95 from invalidation to completion for 24 controls sharing one row. The third shows p95 from a scripted slider key request to the first visible change. Read each cell as earlier → repeat, in milliseconds.

| Engine | API | 1080p completion | 4K completion | Key to visible change |
| --- | --- | ---: | ---: | ---: |
| [Chrome](display/chrome-timing.json) | WebGPU | 13.9 → 12.2 | 14.6 → 12.7 | [26.08 → 24.82](display/chrome-display.json) |
| Chrome | WebGL 2 | 18.5 → 15.1 | 16.0 → 16.1 | 25.20 → 25.94 |
| [WebKit](display/webkit-timing.json) | WebGPU | 21 → 20 | 22 → 21 | [32.71 → 30.37](display/webkit-display.json) |
| WebKit | WebGL 2 | 35 → 32 | 37 → 37 | 33.22 → 22.19 |

Track and glass changed in the same captured display sample on 96/96 keyboard edits. The solid control also changed on 48/48 edits. Chrome WebGL 2 had a slightly higher 4K completion and visible response p95. Its individual 1080p layout rose from 16.9 to 19.3 ms. These are single runs per layout, with other browser tests active on the Mac. The repeat includes input and Search changes as well as renderer changes. Use the command counts for isolated work reductions. The timings include browser dispatch and scheduling. They cannot establish physical touch latency, panel scanout or superiority over SwiftUI.

Recheck the archived runs with `node site/scripts/check-apple-gpu.mjs evidence/web/hardware/render-state/display --display`. To repeat the experiment use the [capture procedure](../display/README.md#reproduce) with a fresh output directory.
