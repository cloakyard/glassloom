# Replaying recorded swipe input against SwiftUI

The [contact replay](../../../../../site/scripts/test-swipe-contact.mjs) gives two Web builds the same [WKWebView input](../baseline/) and compares them with the same [SwiftUI positions](../swiftui/). This isolates control changes from variation in gesture delivery between simulator runs.

## Results

Each entry compares [glassloom-4c19128f4a2a2198](before.jsonl) with [glassloom-4e75ed0cb4922a1b](after.jsonl). Errors are in CSS pixels, with one CSS pixel per native point. Each trial contributes one mean absolute error per interval. The last column reports the largest single absolute error including launch. The speed, direction and refresh rows group the same 288 trials in different ways.

| Trials | Launch | First 100 ms | After 100 through 600 ms | Peak |
| --- | ---: | ---: | ---: | ---: |
| 500 pt/s | 6.440 → 4.889 | 2.636 → 2.353 | 0.421 → 0.441 | 11.397 → 11.282 |
| 900 pt/s | 24.033 → 10.863 | 9.685 → 4.745 | 0.498 → 0.340 | 35.427 → 21.427 |
| 1,600 pt/s | 19.567 → 4.798 | 28.967 → 17.047 | 7.607 → 5.836 | 53.440 → 33.173 |
| Opening | 16.547 → 6.501 | 15.569 → 8.561 | 3.424 → 2.396 | 53.123 → 32.840 |
| Closing | 16.813 → 7.199 | 11.957 → 7.535 | 2.261 → 2.015 | 53.440 → 33.173 |
| 60 Hz | 14.695 → 6.246 | 12.154 → 7.881 | 2.704 → 2.239 | 41.640 → 33.173 |
| 120 Hz | 18.665 → 7.455 | 15.372 → 8.216 | 2.980 → 2.172 | 53.440 → 30.459 |
| All | 16.680 → 6.850 | 13.763 → 8.048 | 2.842 → 2.206 | 53.440 → 33.173 |

The [intermediate replay at `eaf49a90e`](https://github.com/cloakyard/glassloom/blob/eaf49a90ea5f9310d6c6c37d86cf5a8d14810726/evidence/verification/swipe-motion/contact/replay/README.md) used `glassloom-452e30c986fa9d3a`. Slowing the initial pickup reduced mean launch error to 6.850 px and first-100-ms error to 8.828 px. At 900 pt/s the later error rose from 0.498 to 2.404 px. Carrying the pickup speed into release in the direction of travel reduced that error to 0.340 px. The peak error at this speed rose slightly from 20.966 px in the intermediate build to 21.427 px.

Both builds in the table completed all 288 gestures without any measured backward step. At 500 pt/s the later error still rose by 0.020 px, and fast swipes still showed the largest deviations. A second run of each build produced identical records.

## Measurement

- Each of the 24 source gestures drove the control in Chromium, Firefox and WebKit, in both reading directions and at two frame cadences. That gives 288 launches and 10,656 later positions per build. The source gestures came from [XCTest](../../../../../reference/search-web/SwipeContactTests.swift) on iPhone 17 and iPad A16 simulators running 27.3. Each opened or closed the same two-action tray with a 100 pt pull.
- The replay uses a 360 CSS pixel test row with two 70.375 px actions. Each recorded pointer event retains its timestamp and x coordinate, mirrored in right-to-left mode. The test advances frame callbacks up to each recorded listener time, with input first on exact ties. Closing trials start with the trailing tray fully open.
- Time zero is the observed delivery of the release on each platform. The replay linearly interpolates the native presentation layer's two surrounding samples at launch. It then seeks the browser's real CSS animations at the positive offsets of native display callbacks through 600 ms. Native origins are 16 pt on the phone and 20 pt on the tablet. The comparison uses the available samples without extrapolating a missing frame.
- Each trial checks the command count, open state, tray availability, both animations, final position and cancellation of pending callbacks. The reversal measurement follows the face through the scheduled pre-release frames, launch and the later samples. A backward step above 0.5 px warrants review.

The December 29, 2026 replay used macOS 27.3.1, Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. Synthetic events reproduce previously observed touch times. Actual physical touch, browser presentation cadence and hardware latency remain unverified here.

## Reproduce

Install the [browser dependencies](../../../../../docs/agent-inspection.md#first-replay) and set `PACKAGE_DIR` to a Web preview containing a single versioned module directory. From the root run

```sh
node site/scripts/test-swipe-contact.mjs "$PACKAGE_DIR"/glassloom-*
```

The test compares each engine's mean errors at launch, in the first 100 ms and in the later interval with the saved baseline. It rejects backward steps over 0.5 px. Append `--baseline` to record these differences on an older build while retaining the outcome checks.
