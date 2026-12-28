# Restoring artwork as a lower glass layer changes

A changing tab bar used to invalidate the entire area that both layers sampled. If the artwork and storage are still valid, [the shared planner](../../../../../../../../ports/web/glass.mjs) now restores the pixels covered by the previous lower layers. It redraws the glass in order. When the bar expands, the next upload can include a margin along its advancing side, bounded to one eighth of the new footprint. A change of artwork, a gap between uploaded regions or a new texture allocation still requires a fresh base.

## Backdrop transfers

Each row covers 25 poses of the Coastline example at 2× scale on macOS 27.3.1. The same counts held for WebGPU and WebGL 2 in Chromium 161.0.8219.4 on Apple M2 Max and on SwiftShader. The browser replay uses synthetic touch events on a controlled clock. Each count is the pixel area requested by canvas transfers. It cannot measure internal driver bandwidth or frame rate.

| Layout | Earlier pixels | Revised pixels | Reduction | Calls before → after |
| --- | ---: | ---: | ---: | ---: |
| 820 × 1180, light | 2,063,199 | 998,175 | 51.62% | 13 → 11 |
| 820 × 1180, dark | 2,063,199 | 998,175 | 51.62% | 13 → 11 |
| 390 × 844, light | 5,210,403 | 2,135,066 | 59.02% | 25 → 25 |
| 390 × 844, dark | 5,224,443 | 2,144,426 | 58.95% | 25 → 25 |

The [earlier Metal run](before/metal.json) and [revised Metal run](after/metal.json) matched on all 200 poses. The [earlier software run](before/swiftshader.json) and [revised software run](after/swiftshader.json) also matched. Within each run the [replay](../../../../../../../../site/scripts/measure-coast.mjs) compared every composited overlay with its full redraw. Between runs, the ordered digests matched for the same adapter, backend, layout and theme. The number of draw calls stayed the same.

In a separate [overlap test](../../../../../../../../site/scripts/test-overlay-consumer.mjs), removing keyed artwork required 3,906 pixels compared with 57,960 on a new photograph. Shrinking the clip restored the entire previous write. Reopening it restored just 56 × 14 pixels. The test compares the full scene against fresh renders through layer removal, reintroduction, motion, clipping, changes of source and recovery.

The extracted preview `f5b278f2da54` also passed 1,000 restore checks each in [Chromium](validation/chromium-validation.json) and [WebKit](validation/webkit-validation.json). These cover rotation, panel, tab and page restoration. Both runs check behavior independently of timing.

## Presentation on iPad

The [earlier](before/results.json) and [revised](after/results.json) modules ran the same [matched turns with timing probes](../pipeline/README.md#reproduce). Xcode 27.3 drove synthetic touch on an iPad A16 simulator with iPadOS 27.3. WKWebView used WebGL 2. Two light and two dark turns per host cover two speeds and two pauses. The timings below are medians in milliseconds from UIKit receipt. First and broad begin at press. Search gone and settled begin at lift.

| Run | First | Broad | Search gone | Settled |
| --- | ---: | ---: | ---: | ---: |
| Earlier Web | 35.65 | 60.70 | 44.55 | 358.40 |
| Paired SwiftUI | 13.50 | 44.30 | 18.50 | 392.35 |
| Revised Web | 42.35 | 62.50 | 36.55 | 375.00 |
| Paired SwiftUI | 12.35 | 44.00 | 17.45 | 389.85 |

**Press feedback still trails SwiftUI.** On the revised run the first visible change arrived later than on the earlier run, and the detached Search button disappeared sooner on lift. The page marker and the glass changed on the same recorded frame for all eight Web presses and eight lifts. All 2,501 graded frames kept the gap clear. First observed completion on press was 20.40 ms before and 19.55 ms after. This includes JavaScript scheduling and polling delay.

Concurrent simulator and browser tests increased host load. Clock mapping uncertainty reached ±1.69 ms. The largest per-take p90 movie residual was 5 ms for Web and 8.33 ms for SwiftUI. These samples cannot attribute the timing changes to the renderer. Repeat in isolation on physical hardware, alternating the order. Compare the presentation trace with a run without a fence.

## Replay

Use a new path for the offline viewer. Switch between press and lift below the crops. The samples above the table follow the press.

```sh
repair=evidence/interaction/convergence/search-web/tablet/drag/presented/repair
python3 scripts/view-search-pair.py target/repair.html --pipeline --before "$repair/before" --after "$repair/after"
python3 -m unittest scripts.test_search_pair
node site/scripts/measure-coast.mjs "$GLASSLOOM_WEB_PACKAGE" --apple-gpu
node site/scripts/measure-coast.mjs "$GLASSLOOM_WEB_PACKAGE"
```

Use `glassloom-005e5933d579c602` for the earlier run and `glassloom-64f49e0370e16530` for the revision. Regrading the simulator movies requires the full recordings. The archived data contains their hashes, input times, clock exchanges and sampled frames.
