# Drawing overlapping glass in Aperture

During the same hold, drag and reversal, WebGL 2 used **99 → 12 copies on iPhone** and **43 → 11 on iPad** per typical drawing update. The first and second runs of each build had the same medians. The area copied per update stayed within 1%. The [renderer's transfer tile](../../../ports/web/webgl.mjs) can grow when glass overlaps a large panel. The same shader still draws the glass, in the same order.

## Simulator checks

On December 28, 2026 we ran the [scene gesture](../../../reference/aperture/SceneTests.swift) with Xcode 27.3 on macOS 27.3.1 (26C91), Apple M2 Max. Each iOS or iPadOS 27.3 simulator opened the previous offline page, the revised page twice and the previous page again. The iPhone 17 used 402 × 874 pt at 3× and the iPad A16 used 820 × 1180 pt at 2×. Both used portrait orientation, dark appearance, standard motion, Clear and Circle. Each page ran in WKWebView on WebGL 2 with all three glass plates live.

| Simulator | Build | Median copies | Median draws | Mean copied pixels per update in each trial | Updates during outward sweep | Page events |
| --- | --- | ---: | ---: | --- | --- | --- |
| [iPhone 17](iPhone-17.json) | Previous | 99 | 111 | 1,110,536 and 1,108,165 | 8 and 12 | 22 and 28 |
| iPhone 17 | Revised | 12 | 24 | 1,107,788 and 1,107,890 | 11 and 10 | 28 and 30 |
| [iPad A16](iPad-A16.json) | Previous | 43 | 55 | 485,464 and 485,779 | 12 and 15 | 31 and 22 |
| iPad A16 | Revised | 11 | 23 | 485,589 and 485,708 | 16 and 16 | 32 and 32 |

XCTest held Whitewater, crossed Blue hour to Spectrum, paused, reversed and released on Blue hour. Every run kept Whitewater selected through the final pointer event. The visible caption, selected tab and accessibility selection then agreed on Blue hour. All labels kept their accessible bounds. The full pages differ by the renderer, adaptive sampling and the vertical-exit fix. The isolated test below changes only the copy strategy on this path.

The [page probe](../../../reference/aperture/SceneProbe.swift) counts WebGL commands grouped by document timeline timestamp. Each row contains time, draw count, copy count, copied pixels, mipmap count and texture uploads. The sweep includes timestamps from 325 ms up to 625 ms after pointer down. The app can skip work during holds. Browser delivery and simulator load varied. The overlap in phone counts rules out a confident claim about smoother presentation from these trials alone.

This measures command volume. Physical touch latency, visible title timing and frame pacing remain open. The earlier [SwiftUI comparison](../../interaction/aperture/swiftui-27/turns/README.md) found an outward delay. The spring settings are unchanged. These trials used command logs without a screen recording.

## Pixel comparison and memory

The [comparison](../../../site/scripts/test-webgl-tiles.mjs) renders the same layers through the adaptive and low-memory paths. It checks every RGBA byte, partial tiles, one-pixel strips and resizes, clipping, retained frames, suspension and restoration. Each of the [three renderer runs](tiles.json) matched **42,695,448 pixels across 48 frames**, including opaque and alpha canvases. Chromium on Metal, WebKit on the Apple GPU and Chromium on SwiftShader each copied 8,023,716 pixels in 216 calls, down from 694. Readback makes this test unsuitable for timing.

The earlier tile requested 48 KiB for RGB8 or 64 KiB for RGBA8. A large panel can now use up to 768 KiB or 1 MiB respectively, excluding driver padding. The tile grows only for sufficiently large updates, stays within one eighth of the backing area above the minimum size and returns to 128 px on a low-memory retry. Loss of overlap and suspension release the texture.

## Packaged preview

The [consumer checks](../../web/consumer.json) passed in Chromium, Firefox and WebKit. Two ZIP builds of `glassloom-44e96e80d175ef83` had SHA-256 digest `f766d2618b05dfad67417b7b1ae2223724ba4571445a5f44df2e931d3947256c`. All 84 checksums matched after extraction. The extracted modules matched the ones used in the pixel comparisons.

[Chromium](package/chromium-validation.json) and [WebKit](package/webkit-validation.json) each passed 1,000 WebGPU and WebGL 2 recovery checks on the M2 Max. The extracted build reproduced the [vertical exits](../dock-feedback/vertical/after.json) and [sampling counts](../adaptive-reuse/after.json) byte for byte. The [mixed photo results](../slider-web/package/adaptive-motion.json) matched apart from the module identifier. All 144 labels passed 4.5∶1, with zero misses on 120 rapid Clear changes.

## Repeat

Build the baseline from `49150adb6` in a separate checkout and copy its `target/Aperture.html` to `target/Previous.html` here. Use the [simulator prerequisites](../../interaction/aperture/swiftui-27/turns/README.md#reproduce). Stop virtual machines before booting either simulator. Use fresh output directories.

```sh
node site/scripts/build-aperture.mjs
for model in iPhone-17 iPad-A16
do
  scripts/capture-aperture-pair "$model" target/Aperture.html "target/work/$model" --compare-work target/Previous.html
done
python3 scripts/check-aperture-work.py --capture target/work --output target/graded
node ports/web/build.mjs target/tile-preview
node site/scripts/test-webgl-tiles.mjs target/tile-preview/glassloom-*
node site/scripts/test-webgl-tiles.mjs target/tile-preview/glassloom-* --apple
```

Run `python3 scripts/check-aperture-work.py` to recheck the archived trials, build identities, geometry, event order, command counts and pixel totals without booting a simulator.
