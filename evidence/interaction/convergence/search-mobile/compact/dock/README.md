# A smaller first WebGL program for Coastline

The [0.3 dock option](../../../../../../ports/web/README.md) reduced WebGL 2 fragment source from 81,584 to 68,255 bytes. On an M2 Max the median warm time from interactive to live glass fell by 4.8 ms at phone width and 5.5 ms at tablet width. **Cold iPhone startup remains open.** Both new phone captures showed solid Search on opening. Both returned to glass.

## What the renderer draws

Coastline uses the shared shader for tabs, raised selections, round buttons and circular corners. The [generator](../../../../../../scripts/webgl-shader.py) excludes unsupported paths from this WebGL variant. WebGPU reuses the existing controls pipeline. A layer outside the selected variant triggers a permanent switch to the general program before drawing that stack. The [consumer](../../../../../../site/scripts/test-standalone-consumer.mjs) exercised nine WebGL and four WebGPU reasons to switch, keeping the same context or device. The JavaScript entry grew by 450 bytes and the [preview ZIP](../../../../../performance/control-usage/README.md#web) grew by 201 bytes.

The [direct WebGL comparison](pixels.json) drew 144 cases with Chromium SwiftShader, bypassing the surface switch so a fallback could not hide a mismatch. All 4,838,400 pixels matched each of two reference programs, including alpha. Cases covered 1× and 2×, both appearances, increased contrast, clear through frosted glass, button presses, magnification and three tab plate positions. The [16 hardware crops](crops.json) also matched across builds. Each backend captured the solid and live dock at 402 and 820 CSS px in both appearances at 2×. The hashes cover decoded RGB, with one hash per identical pair.

## Warm hardware comparisons

Apple M2 Max, macOS 27.3.1, Chromium 161.0.8219.4, December 30, 2026. The [first run](forward.jsonl) alternated the two builds after a warm-up. The [second](reverse.jsonl) reversed the package arguments. Each row in the [report](timing.json) covers 16 pairs. The page clock measures renderer readiness and the next animation callback. Physical presentation and input latency require separate measurements.

| Backend and width | Median to live, ms | New build faster | Median to next callback, ms |
| --- | ---: | ---: | ---: |
| WebGL 2, 402 | 83.45 → 78.65 | 10 of 16 | 92.70 → 87.90 |
| WebGL 2, 820 | 85.65 → 80.15 | 12 of 16 | 94.70 → 88.85 |
| WebGPU, 402 | 39.30 → 40.00 | 8 of 16 | 46.60 → 44.40 |
| WebGPU, 820 | 43.30 → 41.65 | 14 of 16 | 47.20 → 48.00 |

## Cold WebKit openings

The [first comparison](comparison.json) ran the previous build first. The [repeat](repeat/comparison.json) started with the new build. Each device used a fresh iOS or iPadOS 27.3 simulator with WebGL 2, XCTest taps and typing, normal HTTP caching and no server delay. The same Mac ran one simulator at a time, with varying background load. Before is `glassloom-fc25c195e95b2a86` and after is `glassloom-b0d7979184ed1a70`. Times below are milliseconds. Negative screenshot offsets precede the page’s live mark.

| Device and take | Interactive to live | Opening request relative to live | First tap relative to live | Visible Search |
| --- | ---: | ---: | ---: | --- |
| [iPhone 17 before](before/iPhone-17/startup.json) | 2,112 | +257 to +482 | +1,006 | Glass |
| [iPhone 17 after](after/iPhone-17/startup.json) | 1,963 | −211 to −72 | +346 | [Solid](after/iPhone-17/rest.json) |
| [iPhone 17 after, repeat](repeat/after/iPhone-17/startup.json) | 2,252 | −152 to +24 | +450 | [Solid](repeat/after/iPhone-17/rest.json) |
| [iPhone 17 before, repeat](repeat/before/iPhone-17/startup.json) | 1,911 | +634 to +791 | +1,104 | Glass |
| [iPad A16 before](before/iPad-A16/startup.json) | 1,478 | +443 to +603 | +1,001 | Glass |
| [iPad A16 after](after/iPad-A16/startup.json) | 2,112 | +681 to +852 | +1,356 | Glass |
| [iPad A16 after, repeat](repeat/after/iPad-A16/startup.json) | 1,827 | +272 to +465 | +854 | Glass |
| [iPad A16 before, repeat](repeat/before/iPad-A16/startup.json) | 1,942 | +583 to +773 | +1,214 | Glass |

Both misses occurred before a successful tap. On the second phone opening the screenshot request crossed the live mark. The sampled color still matched the solid fallback. All eight returns showed glass, with identical return crops across versions. The 25 phone and 24 tablet control bounds matched in both comparisons. Some editing captures differed near the caret and one tablet outside-tap crop differed in a 1 × 2 pixel box. The [phone](after/iPhone-17/rotation.json) and [tablet](after/iPad-A16/rotation.json) each passed six rotation checkpoints through editing, selection and return. Submission revisits reached live glass in 114–173 ms. These samples cannot establish a cold speedup or a failure rate.

The next measurement should separate time spent waiting for shader completion from callback scheduling. The new phone visits took 1,564 and 1,813 ms from the last link call to the first status check. Keep the original opening capture and first-press behavior when measuring a change. Waiting for the canvas before capturing would conceal both misses.

## Reproduce

With the site dependencies, Playwright browsers and Pillow installed, replay either comparison offline. The viewer checks the samples against the lossless image strips. A successful replay preserves the two failed openings.

```sh
study=evidence/interaction/convergence/search-mobile/compact/dock
mkdir -p target
python3 scripts/view-webkit-startup.py target/Dock.html \
  --before "$study/before" --after "$study/after" --report target/dock.json
cmp target/dock.json "$study/comparison.json"
node site/scripts/test-webkit-startup.mjs target/Dock.html --dock
python3 scripts/view-webkit-startup.py target/Dock-repeat.html \
  --before "$study/repeat/before" --after "$study/repeat/after" --report target/dock-repeat.json
cmp target/dock-repeat.json "$study/repeat/comparison.json"
node site/scripts/test-webkit-startup.mjs target/Dock-repeat.html --dock-repeat
python3 scripts/compare-coast-latency.py "$study/forward.jsonl" "$study/reverse.jsonl"
python3 -m unittest scripts.test_webgl_shader scripts.test_webkit_search_startup
```

Set `GLASSLOOM_WEB_PACKAGE` to the extracted preview directory. Run the [paired hardware commands](../ready/README.md) with both extracted builds. For new iPhone and iPad runs, follow the [strict opening check](../snapshots/README.md#inspect-the-captures).

```sh
node site/scripts/test-dock-pixels.mjs "$GLASSLOOM_WEB_PACKAGE"/glassloom-*
node site/scripts/test-dock-startup.mjs
node site/scripts/test-webgl-validation.mjs
```
