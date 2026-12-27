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

## Search material on a matched background

In Coastline’s light appearance the tablet bar used to look paler than the SwiftUI bar. The detached phone buttons had the opposite problem. The example now uses the same translucent wash on the tab plate, expanding field and circular caps. The selected tab has a deeper blue fill, and the foreground uses darker ink.

The [paired probe](../../../../site/scripts/measure-search-glass.mjs) replaces just the landscape painter in an in-memory copy of the packaged example. The measured background must equal the reference RGB (25, 89, 128) on every row. It compares the median of each color channel in 14 fixed 6 × 6 pt patches away from text, symbols, shadows and the rim. The phone editing crop aligns the field to its native row because desktop Chromium has no software keyboard.

| Sample | SwiftUI RGB | [Previous Web RGB](wash-before.json) | [Updated Web RGB](wash.json) |
| --- | --- | --- | --- |
| Phone tab plate | 121, 182, 218 | 147, 193, 223 | 122, 183, 216 |
| Phone Search circle | 121, 181, 218 | 89, 161, 205 | 114, 180, 215 |
| Phone editing field | 121, 181, 218 | 146, 193, 223 | 122, 183, 216 |
| Tablet selected tab | 81, 154, 198 | 135, 176, 203 | 82, 153, 200 |
| Tablet selected Search | 82, 154, 199 | 135, 176, 203 | 82, 153, 200 |

Mean absolute error over the 42 channel medians fell from 17.83 to 1.83 levels out of 255. The largest difference fell from 54 to 7. Two consecutive updated runs produced identical reports. The baseline is the host at `af9d244fb`. The module identifier stayed the same because the styles belong to the example. Each report includes the HTML digest.

The comparison used the [iOS and iPadOS 27.3 simulator rows](../search-apple/README.md) and synthetic touch in Chromium 161.0.8219.4 on macOS 27.3.1, M2 Max, hardware WebGPU. These are calibration samples from one light-mode background. They leave other backdrops, text contrast, bevels, dark appearance, moving pixels and physical displays unverified.

## Glass submission cadence

On a Mac with Apple M2 Max, the tablet Search control moved across the toolbar in 33 sampled steps, but its refracted layer drew only 17 times. A translation leaves the size unchanged. The browser therefore sent no resize signal. When the animation ran before an already scheduled surface paint, that paint consumed the latest request. A moving layer can now request a geometry check for the next display tick. The first press also schedules a paint alongside the first movement.

The [previous](queue-before.json) and [current](queue.json) WebGPU traces cover three measured repetitions per viewport after one warmup. The table counts style updates and GPU queue submissions during the one second after each click. Intervals exclude gaps between gestures. Each idle window starts after the measured second and lasts at least 250 ms.

| Viewport and action | Previous submits / updates | Current submits / updates | Median submit gap before → after | p95 gap before → after |
| --- | ---: | ---: | ---: | ---: |
| 402 × 874 at 3×, select | 95 / 98 | 99 / 99 | 16.6 → 16.6 ms | 18.2 → 17.5 ms |
| Phone, edit | 30 / 33 | 33 / 33 | 16.6 → 16.7 ms | 17.1 → 17.3 ms |
| Phone, close | 75 / 75 | 75 / 75 | 16.7 → 16.7 ms | 18.2 → 17.2 ms |
| 820 × 1180 at 2×, select | 51 / 99 | 99 / 99 | 33.3 → 16.7 ms | 33.6 → 17.0 ms |
| Tablet, edit | 30 / 33 | 33 / 33 | 16.6 → 16.6 ms | 16.9 → 17.0 ms |
| Tablet, close | 75 / 75 | 75 / 75 | 16.7 → 16.7 ms | 17.0 → 17.2 ms |

The revised app submitted 414 times for 414 position updates and zero times across 18 idle windows. The first tablet submission after selecting Search moved from 33.4–33.6 ms to 16.6–17.0 ms. Some short intervals varied between runs. The extra renders during travel increase active GPU work. The [controlled clock regression](../../../../site/scripts/test-inspection.mjs) checks WebGPU submissions and WebGL 2 drawing at eight successive steps per rate, followed by rest, at simulated 60 and 120 Hz.

Both measurements used headless Chromium 161.0.8219.4 with synthetic taps, macOS 27.3.1 and an Apple Metal 3 adapter confirmed on the active canvas. The [probe](../../../../site/scripts/measure-search-cadence.mjs) observes spring coordinates and timestamps calls to the WebGPU queue. It does not measure GPU completion, pixels presented to the display, physical touch latency or SwiftUI performance. The measurements were taken during other development tests and need repetition on isolated phone and tablet hardware.

## Reproduce

From the repository root, install the test dependencies once and run the public package test.

```sh
npm ci --prefix site
site/node_modules/.bin/playwright install chromium firefox webkit
mkdir -p target
node site/scripts/test-tab-search.mjs --trajectory target/search-trajectory.json
```

The test builds a temporary Web package by default. Set `GLASSLOOM_WEB_PACKAGE` to an existing unpacked package directory to reuse that build. Omit `--trajectory` to print the measurements without writing a report.

On a machine with hardware WebGPU, capture real browser timestamps or recalculate summaries from a saved trace. The timing probe launches its own browser without a server.

```sh
node site/scripts/measure-search-glass.mjs > target/wash.json
node site/scripts/measure-search-cadence.mjs > target/queue.json
node site/scripts/measure-search-cadence.mjs --summarize target/queue.json
node --test --test-name-pattern 'moving tablet search' site/scripts/test-inspection.mjs
```
