# First WebGL frame and tablet Search

The 0.3 Web build `glassloom-212af6cf27b3c877` reached live glass sooner in 31 of 32 warm WebGL 2 pairs on an Apple M2 Max. Every live hardware crop matched the previous package. The first frame of a new simulator visit still depends on the driver and on when the screenshot lands.

## When the first draw runs

With [`eager: true`](../../../../../../ports/web/README.md#reduce-shader-startup-work), the shared surface can submit the first WebGL draw in a microtask after linking. The browser still gets a chance to show the backdrop before linking starts. Pending input, geometry or backdrop changes keep their scheduled paint. Suspension, revocation and teardown can still cancel the submission. The default schedule and later redraws are unchanged. The [startup test](../../../../../../site/scripts/test-dock-startup.mjs) advances the frame clock around a real shader link or WebGPU configuration and counts draws before and after an interruption.

The [isolated change](isolated/timing.json) reduced median interactive-to-live time by 19.00 ms at 402 px and 12.85 ms at 820 px. The table below covers the [combined build](timing.json) including the Search fix. Each [forward](forward.jsonl) and [reverse](reverse.jsonl) run alternated packages after warming up. The baseline was `glassloom-b0d7979184ed1a70`. Chromium 161.0.8219.4 used hardware rendering on macOS 27.3.1 on December 30, 2026. The computer ran no simulators or guests during these timings.

| Renderer and width | Median to live, ms | Faster pairs | Median to next callback, ms |
| --- | ---: | ---: | ---: |
| WebGL 2 at 402 px | 67.45 → 53.10 | 16 of 16 | 77.65 → 63.80 |
| WebGL 2 at 820 px | 69.90 → 45.45 | 15 of 16 | 80.45 → 56.15 |
| WebGPU at 402 px | 29.65 → 29.90 | 7 of 16 | 32.45 → 31.80 |
| WebGPU at 820 px | 31.55 → 30.90 | 9 of 16 | 38.20 → 32.50 |

Both columns use the page's interactive mark as the origin. WebGPU is a control. The page clock cannot tell us when the display presented the pixels. The [compiler study](../dock-constants/README.md) changed only an experimental shader. These builds use the same WebGL program.

## What changed on screen

The [hardware captures](crops.json) cover phone and tablet widths at 2× in both appearances. The capture holds the shader download for the solid image and releases it for live glass. All 16 live pairs and 15 of 16 solid pairs matched exactly across the two runs. On the first pass, 403 pixels in the old dark tablet WebGL solid image differed from the new one by at most one channel level out of 255. The reverse pass matched. The archive stores each distinct RGB image once as lossless WebP.

In the [direct shader comparison](pixels.json) all 144 cases matched both the controls and general WebGL programs on Chromium SwiftShader. Each comparison covered 4,838,400 pixels including alpha.

## Tablet Search

With Search selected and Reduce Motion enabled, pressing a destination used to update the highlighted tab in the DOM while the glass still showed Search and the solid marker was invisible. Both paths now preview the destination immediately. Cancelling restores Search. A lift over a valid destination selects it once.

The [browser test](../../../../../../site/scripts/test-search-reduced.mjs) starts with a real Search tap, then uses scripted touch events to check the solid marker, foreground pixels, focus and value. Chromium, Firefox and WebKit passed in both reading directions, including switching Reduce Motion during contact. The [Chromium hardware runs](holds.json) used browser touch input for drag, reversal, cancellation, re-grip and release on WebGPU and WebGL 2. Each committed Route once, restored Search on cancellation and left focus on Route. With motion enabled, a second press interrupted the return. With reduced motion, the marker was already at rest.

## Cold simulator visits

The [first comparison](comparison.json) and [repeat](repeat/comparison.json) use fresh iPhone 17 and iPad A16 simulators on the 27.3 runtime. They use ordinary caching and capture Search without waiting for glass. The first comparison overlapped other verification. The repeat ran after those checks, testing the new package first. Devices ran one at a time with both virtual machines stopped. The times below run from interactivity to the first live state. Opening color comes from the pixels.

| Run and model | Prior build, ms | New build, ms | Opening, prior → new |
| --- | ---: | ---: | --- |
| First, iPhone 17 | 2,473 | 2,168 | glass → glass |
| First, iPad A16 | 2,714 | 2,455 | solid → glass |
| Repeat, iPhone 17 | 3,060 | 1,470 | solid → glass |
| Repeat, iPad A16 | 1,435 | 1,389 | glass → glass |

Both runs preserved all 25 iPhone and 24 iPad control rectangles. The new build showed glass in all four opening captures. All eight returns showed glass. The [phone](after/iPhone-17/rotation.json) and [tablet](after/iPad-A16/rotation.json) each passed six rotation checkpoints with the new package.

On the quieter repeat, the time from the last link request to the first status check was 1,147 ms on iPhone and 1,244 ms on iPad for the new build. These waits account for most of the 1,470 and 1,389 ms to live glass. Removing an extra frame after linking cannot remove that wait. This small sample cannot establish a cold-start speedup or a guarantee about the first visible frame.

## Replay

Use Python with Pillow and the project's Playwright browsers. The two HTML reports work offline.

```sh
study=evidence/interaction/convergence/search-mobile/compact/immediate
mkdir -p target
python3 "$study/crops.py"
python3 -m unittest scripts.test_webkit_search_startup.EagerSubmission
for run in immediate immediate-repeat; do
  folder="$study"
  if [ "$run" = immediate-repeat ]; then folder="$study/repeat"; fi
  python3 scripts/view-webkit-startup.py "target/$run.html" \
    --before "$folder/before" --after "$folder/after" --report "target/$run.json"
  cmp "target/$run.json" "$folder/comparison.json"
  node site/scripts/test-webkit-startup.mjs "target/$run.html" "--$run"
done
```

To make fresh captures, use the [dock study commands](../dock/README.md#reproduce) with the two builds above. To pack screenshots, place the first run in `crops-{gl,gpu}-{before,final}` and the reverse run in `recheck-{gl,gpu}-{before,final}` under a work folder. Keep the paired latency report in `final/timing.json`. Run `python3 "$study/crops.py" --pack "$work" --output "$work/report"` with a new output directory.
