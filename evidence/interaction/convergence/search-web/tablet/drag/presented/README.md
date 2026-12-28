# When the Search tab gives way

**After a wide tab selection the separate Search button now disappears at commit.** It previously travelled back across the screen, sometimes leaving the magnifier ahead of its glass. That crossing appeared in 41 captured frames across four gestures. The revised Web replay and both SwiftUI references had zero crossings. The selection lens still follows the finger and springs into the middle slot. A cancelled gesture leaves Search available. Compact layouts, keyboard dismissal, unfinished field transitions and explicit durations keep their field animation.

[Step through the comparison offline](../../../../../../../docs/agent-inspection.md#diagnose-a-delayed-search-lens) or compare these sampled frames. Each strip has SwiftUI on the left, WKWebView on the right, ten samples from the slower turn and ten from the faster turn. Times are relative to the app receiving lift. Each frame is the nearest available sample. The JSON reports retain its measured time.

| Pauses at the far slot, slow and fast | Previous Web build | Revised Web build |
| --- | --- | --- |
| 200 ms and 100 ms | [Original turns](before/turns.png) | [Original turns](after/turns.png) |
| 100 ms and 200 ms | [Exchanged pauses](before/turnsDwell.png) | [Exchanged pauses](after/turnsDwell.png) |

## What reached the simulator display

The [first run](before/results.json) used `glassloom-10ab0f2a849e792b`. The [repeat](after/results.json) used `glassloom-6c51160181dca8b9`, including the shared renderer and contact changes. Times are in milliseconds. The first two columns of timing start at touch receipt. The last two start at lift.

| Run | First local response | Broad rail change | Separate button gone | Rail settled |
| --- | ---: | ---: | ---: | ---: |
| Earlier SwiftUI | 10.0–11.3 | 30.0–42.3 | 11.1–14.6 | 367.8–429.3 |
| Earlier Web | 35.0–45.7 | 69.0–83.3 | 101.0–102.5 | 416.0–449.7 |
| Repeat SwiftUI | 12.0–13.7 | 42.7–47.0 | 13.9–25.6 | 367.3–432.2 |
| Repeat Web | 33.0–60.3 | 73.7–90.3 | 50.8–71.1 | 415.8–482.8 |

WebKit was slower to show the first press in every pair. The slowest launch and settling time both increased in the repeat. The [earlier comparison](../timed/README.md#first-response) measured geometry submitted by a browser. These movies include delivery to the simulated display. Keep both observations when investigating the timing gap. Sample counts, app receipt times and simulator load varied. This experiment does not isolate the cost of rendering from event dispatch or establish physical latency.

## Measurement

On December 28, 2026, Xcode 27.3 on macOS 27.3.1 ran each set on one fresh iPad A16 simulator with iPadOS 27.3, light appearance, 820 × 1180 pt at 2×. Each set ran Web, SwiftUI, SwiftUI with exchanged pauses, then Web with exchanged pauses. The [test](../../../../../../../reference/search-tabs/SearchDragTests.swift) used one continuous synthetic touch in each fresh process. It held the first tab for 300 ms, swept to the third, reversed and released on the middle tab. Both apps received the same requested points and offsets. Each Web page reported live WebGL 2, preserved selection during contact and committed Route after release. SwiftUI committed Saved in the same slot. Neither app opened the keyboard.

The [checker](../../../../../../../scripts/check-search-pair.py) aligns movie timestamps to [display-link targets](../../../../../../../reference/search-tabs/DragClock.swift) independently of the rail. The p90 alignment error was at most 8.3 ms across the two sets. The worst individual residual was 30.3 ms. One intervening recording was excluded because a SwiftUI callback missed its target by 51 ms, outside the existing 50 ms limit. We repeated the entire paired sequence.

- Average 2 × 2 source pixels into one grayscale value per point. On the 350 × 60 pt rail crop, count differences above 15 levels from the resting frame. The local and broad thresholds are 0.5% and 8%. Settling uses the final frame with a 0.5% tolerance.
- Sample the separate control at x 773–803, y 39–69 pt. Count it gone once the mean stays within 30 levels of the final background.
- Watch the empty 162 × 60 pt gap starting at x 580, y 24. Count a crossing frame when at least 100 pixels change by more than 20 levels. This measurement is specific to the recorded backgrounds and orientation.

## Reproduce

Use a fresh output path for each step. The capture requires Xcode 27.3, the iPadOS 27.3 simulator runtime, XcodeGen, Python with NumPy and Pillow, and ffmpeg. Supply an extracted Web preview. Only the diagnostic app and UI test use the observer and Xcode touch bridge. The Web distribution is served unchanged on loopback.

```sh
scripts/capture-search-pair path/to/glassloom-web target/search/paired
python3 scripts/check-search-pair.py target/search/paired target/search/graded
python3 -m unittest scripts.test_search_drag_clock scripts.test_search_pair
```

To remeasure the earlier ZIP use `--baseline` on the checker. That mode reports Web crossings while still enforcing the native, timing and selection checks. The small archive supports frame inspection and validation of page events. Regrading every frame requires the original movies or a fresh capture.
