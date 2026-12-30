# Less WebGPU work between distant controls

Glassloom 0.3 now skips the empty space between distant controls when a live backdrop changes every frame. For a top toolbar and bottom dock at 390 × 740 CSS pixels and 2× scale, the renderer copies **266,778 pixels instead of 1,154,400** into the glass snapshot. It still uploads and presents the complete source. No developer setting is required.

## What changed

The [WebGPU renderer](../../../ports/web/glass.mjs) reuses the same region calculation as the overlay cache. It examines every layer's sampling area, including blur. A gap must separate the two groups. The two rectangles must cover at most half of the combined area and avoid at least 64 KiB of RGBA copying. Otherwise the renderer uses the existing single region.

Only the first snapshot and the initial blur at each resolution use those regions. An upper lens can still read earlier paint, including foreground ink on a lower lens. The renderer copies those changes in their original order. The [regression test](../../../site/scripts/test-live-split.mjs) compares the entire canvas with a single-region draw at each step, including moving the dock toward the toolbar, overlap, a third reader, deeper blur, keyed reuse and a return to live painting.

| Scale | Snapshot pixels before → after | Filter pixels before → after |
| --- | ---: | ---: |
| 1× | 288,600 → 67,132 | 94,511 → 22,146 |
| 1.5× | 649,350 → 167,103 | 215,060 → 55,877 |
| 2× | 1,154,400 → 266,778 | 383,111 → 89,226 |

These counts cover the separated toolbar and dock. Filter pixels sum the scissor areas at lower resolutions. Chromium 161 with SwiftShader and WebKit 27.2 on the Apple GPU each passed all 33 frame pairs on December 30, 2026. The source upload area and final paint areas were unchanged.

## GPU completion time

In headless Chromium 161.0.8219.4 on macOS 27.3.1 (26C91), the [benchmark](measure.mjs) panned a brick photograph behind a fixed toolbar and a moving dock. The M2 Max rendered the previous and current packages on hardware WebGPU. Each call started after drawing the source and ended when the GPU queue reported completion. The interval includes source upload, internal copies and rendering. It excludes presentation, browser layout and physical input.

Each [run](run-1.json) alternated which build went first across four blocks. Every block discarded ten warmup frames per build and timed 40 more. Two [additional](run-2.json) [runs](run-3.json) brought the total to 480 times per build and size. The full-frame hashes matched on eight separate untimed positions for every size and run.

| CSS size and scale | Median before → after (ms) | p95 before → after (ms) |
| --- | ---: | ---: |
| 390 × 740 at 1× | 0.905 → 0.915 | 1.285 → 1.220 |
| 390 × 740 at 1.5× | 0.990 → 0.983 | 1.350 → 1.400 |
| 390 × 740 at 2× | 0.900 → 0.895 | 1.135 → 1.160 |
| 1024 × 768 at 2× | 1.020 → 1.015 | 1.225 → 1.175 |
| 1920 × 1080 at 2× | 1.835 → 1.690 | 2.525 → 2.220 |

At 4K the median improved by 7.9% and p95 by 12.1%. Both fell in all three runs. Phone-sized results varied, with a p95 increase of 0.050 ms at 1.5×. These desktop viewport measurements do not establish a speedup on a phone. The Metal presentation budget remains a separate check.

## Packaged controls on iPhone and iPad

The previous and current builds passed the same eight scaled tab and picker drags in WKWebView. On the [iPhone 17 simulator](iPhone-17.json) at 125% control scale the largest measured edge error rounded to 0.009 pt. On the [iPad A16 simulator](iPad-A16.json) at 200% it rounded to 0.312 pt. The selected lens expanded during contact, tracked the middle option, committed once and returned to its resting bounds. Both simulators ran 27.3 and used XCTest input and the WebGL 2 fallback. This is a separate interaction check from the hardware WebGPU measurement above.

Three builds produced the same 517,635-byte preview ZIP. All 86 checksums and 85 extracted runtime files matched. The [browser consumer](../../web/consumer.json) passed in Chromium, Firefox and WebKit. The extracted package also reproduced every [diagonal stripe and photo sample](../../verification/material-oblique/README.md) across all three rendering variants.

## Recovery after suspension

The extracted build passed 100 rotations and 100 restorations each of panels, tabs and pages per renderer in Chromium. The [allocation meter](../../../site/scripts/measure-recovery.mjs) counted zero live buffer and texture bytes during suspension and after teardown in all three runs. These counts cover resources tracked by the test. They do not measure process memory. Both software backends also passed 100 artwork revocations each, preserving the draft and selection.

The [first-frame measurements](recovery.json) include the canvas copy and pixel readback for verification. A simulated page return also reinitializes the rendering pipeline. Page restore p95 reached 746.8 ms on SwiftShader WebGPU, 65.5 ms on software WebGL 2 and 41.9 ms on hardware WebGPU. The hardware repeat used headless Chromium with the Apple Metal adapter confirmed for every device. Other checks ran concurrently. Use these timings to identify slow recovery paths, separately from steady-state GPU completion and physical display timing.

Run `GLASSLOOM_WEB_PACKAGE="$after" node site/scripts/test-web-consumer.mjs --stress` on the extracted package for the software replay. The [hardware validation guide](../../web/hardware/README.md#repeat) covers the same [100-cycle comparison](../../../site/scripts/check-backdrop-reuse.mjs) in visible browsers.

## Reproduce

Use the site's Playwright installation. The WebKit check needs a WebGPU-capable browser. The timing script takes the output roots of two separate `node ports/web/build.mjs` builds, each containing one versioned module directory. The measured modules were `glassloom-2fb19230da30eeba` and `glassloom-278be39c825341a8`.

```sh
node site/scripts/test-live-split.mjs
node site/scripts/test-live-split.mjs --webkit
node evidence/performance/live-bands/measure.mjs "$before" "$after" "$output"
python3 scripts/check-webkit-dock-scale --regression "$before" "$after" "$new_directory"
python3 evidence/performance/live-bands/verify.py
```
