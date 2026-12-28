# Search on iPad after a tap or hold

Both quick taps changed the lettering after the tab bar had stopped stretching. Returning the labels to their resting resolution earlier reduced the number of visibly late frames from **11 to one**. The lens follows its original path. An initial response gap and a late frame remain.

## What reached the screen

We used Xcode 27.3 on macOS 27.3.1 on December 28, 2026. Each build ran on a fresh iPad A16 simulator running iPadOS 27.3 in light appearance, portrait at 820 × 1180 pt and 2×. XCUITest opened Search, then either tapped the first tab or held it for 300 ms at (304, 54). The keyboard stayed closed. The first pair ran WKWebView followed by SwiftUI. The second reversed that order. Every contact launched its own app process. The Web tests used real WebGL 2.

Both [the earlier build](results.json) and [the revised build](after/results.json) returned to Guide. SwiftUI returned to Listen in the same slot. All 16 gestures kept the gap next to the detached Search button empty across 2,210 frames. The [display clock](../../../../../../../scripts/check-search-pair.py) used 93–119 distinct anchors per contact. The highest p90 absolute residual was 8.4 ms, with a single-frame maximum of 28 ms. Each cell gives the two launch orders in milliseconds.

| App and gesture | First response | Button gone | Rail settled | Late frames |
| --- | ---: | ---: | ---: | ---: |
| Web tap before | 28.0 / 28.7 | 41.8 / 33.6 | 650.2 / 648.6 | 6 / 5 |
| Web tap after | 36.2 / 34.7 | 52.2 / 54.2 | 567.2 / 550.9 | 1 / 0 |
| SwiftUI tap alongside revised Web | 13.7 / 12.8 | 11.1 / 13.4 | 517.8 / 516.7 | 0 / 0 |
| Web hold before | 37.7 / 34.7 | 55.4 / 52.2 | 452.1 / 448.9 | 0 / 0 |
| Web hold after | 27.0 / 27.3 | 55.1 / 36.2 | 435.1 / 417.9 | 0 / 0 |
| SwiftUI hold alongside revised Web | 12.7 / 14.5 | 17.8 / 15.8 | 371.2 / 369.1 | 0 / 0 |

First response starts at the UIKit press receipt. Button dismissal and settling start at the lift receipt. The [same pixel thresholds as the turns](../../drag/presented/README.md#measurement) apply. A late frame is a frame sampled after 550 ms with more than 0.5% of the 350 × 60 rail differing from its final image by over 15 grayscale levels. Settling time is the first sample after the last such change. A first stable sample at 550.9 ms can therefore have zero late frames.

**Initial feedback is still slower than SwiftUI.** Both revised taps first changed later than the previous Web taps. The plain page marker switched on with the rail and off with the button in all eight Web contacts. This is a reason to trace event delivery and presentation before changing the spring. Two orders cannot separate simulator load, the presence of the diagnostic overlay and compositor scheduling. These results do not establish physical device latency.

## Where the late pixels came from

The [tab dock](../../../../../../../ports/web/dock-lens.mjs) painted a 300 pt wide rail from a padded 634 × 88 texture at 2× while the rim was moving. The visible plate had already reached its resting width. Switching to 600 × 88 at the very end changed the lettering, even over inactive tabs. The revised path makes that switch as soon as pressure, stretch and translation return to zero after release. A raised or moving plate continues to reuse its padded texture.

Compare sample 11 (nearest 580 ms after lift) with sample 12 (nearest 700 ms). Outside the first slot, from x 354 through 579 pt, the earlier Web taps changed 96 and 105 pixels. The revised taps changed zero there. Across the entire rail the counts fell from 150 and 159 to 20 and zero. Holds had zero differences at those samples. The [retained pixel test](../../../../../../../scripts/test_search_pair.py) reads both sets of PNGs. Each strip shows SwiftUI on the left and WKWebView on the right. The first 12 rows show the tap and the next 12 show the hold.

| Launch order | Earlier build | Revised build |
| --- | --- | --- |
| Web first | [Earlier frames](taps.png) | [Revised frames](after/taps.png) |
| SwiftUI first | [Earlier frames](repeat.png) | [Revised frames](after/repeat.png) |

**Re-grip cost.** An uninterrupted return still switches from the expanded to the resting texture once. A synthetic second touch 555 ms after lift caught the revised bar after the texture switch. The earlier build was still using its expanded texture. That re-grip cost an extra expansion and return. At 310 ms both builds reused their expanded texture. At 700 ms both needed a new expansion. The capture does not measure a physical device's memory bandwidth.

A [separate experiment](shorter-return.json) shortened the second half of the rim recovery from 1.5 to 1.25 half-periods. It used the phase polynomial `u × (1.25 + 0.5u − 0.75u²)` to preserve entry velocity and end at rest. Across 263 paired poses in six Chromium WebGPU tap replays on an M2 Max, the weighted mean absolute center error improved from 1.05 to 0.98 pt. Width error grew from 1.08 to 1.62 pt and worsened on every tap. We kept the original spring. These estimates weight each recorded gesture mean by the number of visible poses and exclude the first 66.7 ms after lift.

## Repeat the comparison

From a checkout with Python, NumPy and Pillow, generate a local HTML file. The optional browser tests use the site dependencies and the three Playwright browsers.

```sh
python3 scripts/view-search-pair.py target/search-taps.html --taps
python3 -m unittest scripts.test_search_pair
```

Open the viewer and switch between launch orders. Use **Zoom to tabs**, then step between samples 11 and 12. Negative times mark the last idle sample, which can be more than a second before the press.

To capture a new build, set `GLASSLOOM_WEB_PACKAGE` to an extracted preview. Use a Mac with Xcode, the iOS 27.3 simulator runtime, XcodeGen and FFmpeg. Both output directories must be new.

```sh
scripts/capture-search-pair --taps "$GLASSLOOM_WEB_PACKAGE" target/new-tap-movies
python3 scripts/check-search-pair.py target/new-tap-movies target/new-tap-report --taps
```

The default command fails on late frames. For a diagnostic report of the failures, add `--record-late`. This keeps the missed frames and flags them in the log. It still requires a stable tail. Use `--after target/new-tap-report` on the viewer command to inspect another report. The revised simulator input was a local build of `glassloom-b7a0ac6a3104f33d`. All 82 runtime and example files matched the subsequently extracted ZIP.
