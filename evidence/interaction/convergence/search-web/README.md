# Search expansion on the Web

**Easing the first 40 ms reduced the largest edge error from 53.63 to 29.77 px.** At 25 ms the tab rail still contracts too far and the left edge of Search is about 21 px ahead of SwiftUI. All three engines show this gap. At 101.7 ms both Search edges are within 2 px of the reference. They also pass that check at 196.7 ms as the left edge overshoots its resting position.

## Edge errors

Each cell gives **mean absolute error / maximum absolute error** in CSS pixels. Each edge has 38 observations per engine. The [machine-readable report](trajectory.json) and [earlier run before the easing change](before.json) include package identifiers, browser versions, worst timestamps and signed errors, calculated as Web minus SwiftUI. The first three edges have their largest errors at 25 ms. The right edge of Search differs most at time zero, when the recorded pressed circle extends 7 pt past the edge of the Web button.

| Browser | Rail left | Rail right | Search left | Search right |
| --- | ---: | ---: | ---: | ---: |
| Chromium 161.0.8219.4 | 0.24 / 0.53 | 3.15 / 29.77 | 2.83 / 21.38 | 1.95 / 7.00 |
| Firefox 162.0.1 | 0.23 / 0.54 | 3.14 / 29.76 | 2.83 / 21.37 | 1.95 / 7.00 |
| WebKit 27.2 | 0.24 / 0.53 | 3.15 / 29.77 | 2.83 / 21.38 | 1.95 / 7.00 |

## Method and limits

The [SwiftUI reference](../search-apple/README.md) comes from a portrait XCTest tap on an iPhone 17 simulator running iOS 27.3. The [browser test](../../../../site/scripts/test-tab-search.mjs) runs on macOS 27.3.1 with Playwright touch input, a 402 × 874 CSS pixel viewport and a 3× scale. For the timing comparison it selects Search programmatically, advances the animation clock to each [recorded presentation time](../search-apple/expansion.csv) from 0 through 513.3 ms and reads the horizontal edges of the tab rail and field with `getBoundingClientRect()`. One CSS pixel corresponds to one point. Each recorded sample carries equal weight, including repeated positions. The calculation skips blank edges. All four edges were measurable at every nonnegative timestamp.

The Web clock starts at selection. Native time zero is the last sampled frame before the tab group contracted more than 10 pt. There is no measured touch-down timestamp. The native field's left edge moves from 279 to 206.33 pt between 25 and 33.3 ms. Timing uncertainty during that fast movement can materially affect the maximum. We preserve the original timestamps and include the full early discrepancy.

The native measurements follow thresholded image outlines. DOM bounds omit refraction, shadows and the visual handoff to the back button. These measurements cover one opening gesture. Pressure before selection, physical frame delivery, keyboard motion, dismissal, dark appearance and tablet trajectories still need separate comparisons.

The same test checks touch and keyboard behavior at 402 × 874 and 820 × 1180. On the tablet, tapping non-focusable art must release the input before the browser handles the tap. A tap on another field must let that field take focus. From the restored tab row, ArrowLeft in right-to-left layout selects the next tab and dismisses Search. The controlled 60 and 120 Hz clocks also interrupt the launch at 16.7 ms, during the easing interval.

## Reproduce

From the repository root, install the test dependencies once and run the public package test.

```sh
npm ci --prefix site
site/node_modules/.bin/playwright install chromium firefox webkit
mkdir -p target
node site/scripts/test-tab-search.mjs --trajectory target/search-trajectory.json
```

The test builds a temporary Web package by default. Set `GLASSLOOM_WEB_PACKAGE` to an existing unpacked package directory to reuse that build. Omit `--trajectory` to print the measurements without writing a report.
