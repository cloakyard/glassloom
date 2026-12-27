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

Coastline’s light appearance now uses one neutral wash on the tab plate, expanding field and separate caps. A translucent black selection lets the backdrop influence its hue. Across **35 patches on four backgrounds**, mean absolute channel error fell from 15.45 to 5.16 levels out of 255. The largest difference fell from 54 to 29.

The first attempt used a blue wash and selection. It came closest on the original blue fixture. On sand the selected tab lost 73 red levels compared with SwiftUI. We switched to the neutral treatment after seeing this result. All five comparisons improved from the original baseline. The final colors still need an independent test on unseen backgrounds.

| Background and device | Original | Blue tint | Neutral wash |
| --- | ---: | ---: | ---: |
| Blue, iPhone | 17.43 | 2.00 | 4.67 |
| Blue, iPad | 18.24 | 1.67 | 6.24 |
| Gray, iPhone | 13.95 | 6.43 | 2.71 |
| Sand, iPhone | 9.38 | 12.14 | 5.10 |
| Plum, iPhone | 18.24 | 10.14 | 7.10 |

Each value is the mean of 21 absolute differences, with equal weight for each red, green and blue channel in seven 6 × 6 pt patches. Compare the original blue fixture [before](wash-before.json), [with blue tint](wash-tinted.json) and [with the neutral wash](wash.json). The three [other SwiftUI fixtures](../search-apple/backgrounds/README.md) have matching [original](other-before.json), [tinted](other-tinted.json) and [neutral](other.json) reports. Each records the HTML digest. The glass module stays fixed across these comparisons.

The [paired probe](../../../../site/scripts/measure-search-glass.mjs) replaces the landscape painter in memory. It checks that browser and simulator background pixels agree on every row before measuring each channel’s median away from text, shadows and rims. For the focused phone field it aligns the bar to its native row because desktop Chromium has no software keyboard.

The [native rows](../search-apple/README.md) used portrait XCTest taps on iOS and iPadOS 27.3 simulators. The Web test used synthetic touch in Chromium 161.0.8219.4 on macOS 27.3.1, M2 Max, hardware WebGPU at matching 3× and 2× scale. These settled patches leave text contrast, bevels, moving pixels, photos, dark appearance and physical displays open.

## Glass submission cadence

On a Mac with Apple M2 Max, the tablet Search control moved across the toolbar in 33 sampled steps, but its refracted layer drew only 17 times. A translation leaves the size unchanged. The browser therefore sent no resize signal. When the animation ran before an already scheduled surface paint, that paint consumed the latest request. A moving layer can now request a geometry check for the next display tick. The first press also schedules a paint alongside the first movement.

The [original](queue-before.json) and [first corrected](queue.json) WebGPU traces cover three measured repetitions per viewport after one warmup. The table counts style updates and GPU queue submissions during the one second after each click. Intervals exclude gaps between gestures. Each idle window starts after the measured second and lasts at least 250 ms.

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

### Press and release before a click

A later change to the shared button scheduled its release paint before the browser delivered the Search click. A plain scripted click skipped this step. The queue kept running at display cadence but the shader received the previous position. The [regression test](../../../../site/scripts/test-inspection.mjs) now sends the pointer press and release before the click and compares the position at the first draw with the position at the end of each tick.

Before the fix all eight 60 Hz WebGPU steps used a stale position and one extra draw ran after settling. The bar now queues its transition between button feedback and the surface paint. All eight steps were current at 60 and 120 Hz on WebGPU and WebGL 2, followed by zero draws at rest.

The live [before](pressure-first.json) and [after](pressure-synced.json) runs used the hardware and viewport settings above. The phone dismisses with Close. On the updated tablet layout, Escape returns to the tabs.

| Touch phase | Style updates | Queue calls before → after | Time between last style update and last queue call before → after |
| --- | ---: | ---: | ---: |
| Phone selection | 99 | 102 → 99 | 15.7–16.9 → 0.3–0.5 ms |
| Phone Close | 75 | 78 → 75 | 15.7–16.5 → 0.7 ms |
| Tablet selection | 99 | 102 → 99 | 15.9–17.1 → 0.5–0.8 ms |

The other three phases had as many calls as updates in both runs. Total queue calls fell from 426 to 417 for 417 updates. Median submission intervals were 16.6–16.7 ms, with p95 of 17.4–18.6 ms across the six phases. No interval exceeded 25 ms in the updated sample. All 18 idle windows remained quiet. Mutation observers run at the end of a callback, so the small positive differences above are approximate. Only the controlled test inspects the actual position at submission.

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
node site/scripts/measure-search-glass.mjs --backgrounds > target/other.json
# For the two earlier host styles, repeat either command with
# --baseline or --blue-tint in a clone with the corresponding history.
node site/scripts/measure-search-cadence.mjs > target/queue.json
node site/scripts/measure-search-cadence.mjs --summarize target/queue.json
node --test --test-name-pattern 'moving tablet search' site/scripts/test-inspection.mjs
```
