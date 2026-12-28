# When does the iPad selection start moving?

On six returns from Search, the Web lens was already farther left than SwiftUI in **all 36 readable poses within 100 ms of touch receipt**. The size of the difference depends on when the comparison starts. SwiftUI first changed on screen 14–28 ms after the app received the press. The Web replay measures geometry sent to the renderer, before presentation.

The [paired tap and hold movies](presented/README.md) show a later response on Web and a separate label change as the rim settles. The [live drag recordings](../drag/presented/glide/README.md) illustrate why this matters. WKWebView took longer than SwiftUI to show the first change. Delaying a Web control to fit a recording could make it feel slower still. The measurements leave the product spring and input timing unchanged.

## Two clocks for the same frames

We recorded two independent XCUITest sessions on December 28, 2026 using Xcode 27.3 (27C47) on macOS 27.3.1. Each session used a fresh iPad A16 simulator running iPadOS 27.3 in portrait, 820 × 1180 pt at 2× in light appearance. Each returned from Search to Listen twice by tapping and once by holding for 300 ms.

| SwiftUI session | Press to first visible change, ms | App contact duration, ms | Last detached button, ms from press |
| --- | --- | --- | --- |
| [One](../../../search-apple/back/clock/one/replay.json) | 15.0, 27.5, 28.0 | 72.7, 80.0, 309.2 | 75.0, 77.5, 308.0 |
| [Two](../../../search-apple/back/clock/two/replay.json) | 14.0, 26.3, 19.3 | 81.1, 78.9, 309.6 | 77.3, 78.0, 309.3 |

The [observer](../../../../../../reference/search-tabs/DragClock.swift) logs each delivery and its UITouch timestamp. A strip above the controls encodes the display callback, its target time and the event count. We kept the 600 Hz movie timebase and used the median offset of 86–88 distinct targets per gesture over 1.5 s. The 90th percentile absolute residual varied from 6.3 to 7.7 ms. The largest residual was 16.7 ms. Lift and the last detached button agreed within 4 ms.

The [contour check](../../../../../../scripts/check-search-tap-clock.py) read both edges in 191 of 226 frames in the first movie and 194 of 225 in the second. Excluding six idle frames leaves 379 measurable poses in 445 frames. No interpolated native edges enter the scores.

* **Visual** starts the Web replay on the first visibly changed SwiftUI frame and lifts on the last frame with the detached button.
* **Receipt** uses delivery times for both events, even if release falls between frames. Both replays sample the same SwiftUI frames. The first 100 ms always starts at receipt.

## What the timing changes

Mean absolute difference in points within the first 100 ms. Center and width are independent. The peak is the largest absolute center error.

| Session | Clock | Poses | Mean center | Mean width | Peak center |
| --- | --- | ---: | ---: | ---: | ---: |
| One | Visual | 16 | 16.83 | 3.51 | 31.19 |
| One | Receipt | 16 | 52.36 | 10.78 | 69.67 |
| Two | Visual | 20 | 11.10 | 2.22 | 26.99 |
| Two | Receipt | 20 | 50.82 | 9.63 | 68.58 |

As a sensitivity check, we shifted only the sampled Web curve by 0–35.75 ms in quarter-millisecond steps, interpolating between submissions. The offset that minimized mean center error on session one was 21.25 ms. Applying it unchanged to session two would give 6.94 pt mean center error and 1.87 pt mean width error. This is a diagnostic estimate. It cannot isolate compositor delay, input delivery or a spring mismatch. The viewer and table keep the original samples.

The [previous WebGPU](old-hardware.json) and [previous WebGL 2](old-webgl.json) reports used `glassloom-5c8637166b952d8e`. The [WebGPU timing study](new-hardware.json) and [WebGL 2 timing study](new-webgl.json) reports used `glassloom-b7a0ac6a3104f33d`. All 60 gesture and clock combinations matched the samples and scores of `glassloom-1edbb86d34334c47` before the [label fix](presented/README.md). Chromium 161 on an M2 Max submitted matching bounds on both Metal paths. With [fewer keyframes](../../../../../performance/web-lift/glide/README.md), center and width changed by at most 0.02 pt across 890 paired samples per backend. The [opaque reports](new-trajectory.json) cover Chromium, Firefox and WebKit separately.

## Inspect or reproduce

Run from the repository root with NumPy and Pillow. Open the generated HTML offline. Use the slider or arrow keys to follow the selection, **Early peak** for the largest center difference on the receipt clock, and **Release** for the first frame at or after lift.

```sh
mkdir -p target
python3 scripts/check-search-tap-clock.py
python3 scripts/compare-search-tap-clock.py --viewer target/tablet-clock.html
python3 -m unittest scripts.test_search_tap_clock
node site/scripts/test-tablet-clock.mjs target/tablet-clock.html
```

The Node checks need the site dependencies and Playwright browsers. Set `GLASSLOOM_WEB_PACKAGE` to an extracted preview folder to inspect a particular build. The hardware runs require Metal. Each checked replay compares early and landing errors to the retained report for that exact gesture, clock and browser. Increasing a mean or peak by more than one point fails the check. To collect experimental measurements without the error limits use `--measure-hardware`, `--measure-webgl` or `--measure-only` with an extracted package. For another comparison, place the reports in a new directory beside copies of the two old reports and pass that directory to `compare-search-tap-clock.py --directory`.

```sh
node site/scripts/test-search-tablet.mjs --tap-clock --hardware new-hardware.json
node site/scripts/test-search-tablet.mjs --tap-clock --webgl new-webgl.json
node site/scripts/test-search-tablet.mjs --tap-clock --trajectory new-trajectory.json
```

To collect a fresh SwiftUI reference with Xcode, XcodeGen, the iOS 27.3 runtime and FFmpeg, use new output paths. The capture script creates and removes a disposable simulator. Use a separate session for validation.

```sh
scripts/capture-search-tabs iPad-A16 target/new-taps back-clock
python3 scripts/check-search-tap-clock.py --capture target/new-taps --directory target/new-clock
```
