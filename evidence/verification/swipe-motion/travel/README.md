# Swipe thresholds and edge resistance

On iPhone 17 and iPad A16 simulators, a 24 pt pull left a SwiftUI list row still. A 26 pt pull moved it just 1 pt before lift, then opened the tray. An open row closed after a 30 pt push in the opposite direction. Requiring 40% of the tray width after pickup missed short gestures. The [Web row](../../../../ports/web/swipe.mjs) now commits fresh touch gestures once they pass the 25 px pickup. Mouse, pen and re-grips retain a proportional threshold.

For releases while the finger is still moving, see [one and two-action trays at three swipe speeds](../speed/README.md).

## Edge travel

Both devices used a single trailing “Later” action with full swipe off. At an open stop of roughly 75.5 pt, a 120 pt pull has 19.5 pt left after pickup and normal travel. The native row stretches about 8 pt further. On a 165 pt pull the stretch reaches 18.5 pt. Raising excess distance to the power 0.7 fits the sampled stretches in both directions, including the 2.4 pt return past closed. This is an empirical approximation. The row and action tray return together, but a pull through closed moves only the row. The opposite action stays hidden and inert.

Rows share two precomputed [spring curves](../../../../ports/web/menu-motion.mjs) for moving and stationary releases. After a stationary touch, the clock accelerates from rest over 66⅔ ms. This accounts for the approximately 33 ms between lift and the first visible native displacement in the [earlier measurements](../README.md). The controller uses the time since the last movement of at least 1 px to distinguish a hold of 100 ms or more. Moving releases and explicit spring settings keep their original timing. Reduced motion and a zero duration skip both stretch and return animation.

## Browser replay

The [Playwright test](../../../../site/scripts/test-swipe-motion.mjs) replays 24 gestures in both directions in Chromium 161, Firefox 162 and WebKit 27.2 on macOS 27.3.1 (26C91). Each gesture starts at the measured SwiftUI stop so a wrong landing cannot change the next trial. Synthetic pointer events include a 450 ms hold. The test pauses the actual browser effects at native sample times, with no time offset. Each version contributes 11,004 held positions across both layouts, three browsers and two native reference series. The 18 cases per version include separate checks for zero duration and reduced motion.

| Measure | [Earlier module](baseline.jsonl) | [Revised module](browsers.jsonl) |
| --- | ---: | ---: |
| Correct destinations per 24 gestures, each browser and layout | 20 | 24 |
| Largest difference at lift | 18.48 pt | 0.18 pt |
| Largest difference at a native sample | 75.22 pt | 1.13 pt or less |

The earlier module was `glassloom-8c471841db215c12`. Its largest error includes landing at the wrong stop. It missed the 40 and 26 pt opening pulls and the 48 and 30 pt closing pulls. The revised module `glassloom-6aea22b6140638f7` also passed a two-sided check. After pulling through closed, catch the stretch, tap or release vertically, then catch it again. Even with an opposite full-swipe action, no button appeared and no command ran. The test also checks the duration of a custom spring after a hold.

## Simulator replay

Xcode 27.3 used [one XCTest sequence](../../../../reference/search-web/SwipeTravelTests.swift) for the [SwiftUI List](../../../../reference/search-web/Swipe.swift) and the [WKWebView fixture](../../../../reference/search-web/SwipeRow.html). Each drag started at x = 206 pt, used slow velocity and held for 450 ms before lift. The [checker](../../../../scripts/check-swipe-motion) compares presentation layer and browser positions every 10 ms for 600 ms after lift, including the endpoints. It grades final state, action history, hidden and inert attributes and animation cleanup separately. Native and Web traces use their own lift clocks. No frames are shifted to reduce error.

| Simulator | Native trace | Web trace | Matching stops | Largest lift error | Mean error | Peak error |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| iPhone 17 | [iOS 27.3](swiftui/iPhone-17.json) | [WebKit](web/iPhone-17.json) | 24/24 | 0.17 pt | 0.14 pt | 1.11 pt |
| iPad A16 | [iPadOS 27.3](swiftui/iPad-A16.json) | [WebKit](web/iPad-A16.json) | 24/24 | 0.00 pt | 0.09 pt | 1.03 pt |

The December 29, 2026 replay compared 1,464 positions per device. For the 60 pt opening and 56 pt closing pulls, the [previous Web build](../README.md#compare-with-swiftui) peaked at 6.71 pt. On the same two pulls the largest difference was 0.75 pt in this run. The broader sweep includes a 26 pt opening pull and a 30 pt closing push.

An intermediate build left the empty tray hidden but without the inert flag after pulling through closed. The final build cleared both the actions and their availability in every trial. A separate check rejected 28 altered traces, including this stale state, an unexpected action and a missing gesture.

These samples test slow, held drags and include the distances used to fit the response. They do not establish flick behavior, multiple native actions, other slot widths, hardware presentation latency or physical touch. One CSS pixel corresponds to one point in this fixture.

## Repeat

From the repository root with [browser dependencies](../../../../docs/agent-inspection.md#first-replay) installed, run the saved checks and replay the current Web source.

```sh
python3 scripts/check-swipe-motion --travel --check-recorded
node site/scripts/test-swipe-motion.mjs
```

To collect fresh traces, set `PACKAGE_DIR` to the extracted `glassloom-web` directory. The last command requires Xcode, XcodeGen, both simulator models and the 27.3 runtime. It creates one simulator at a time and requires an unused output directory.

```sh
node site/scripts/test-swipe-motion.mjs "$PACKAGE_DIR"/glassloom-*
python3 scripts/check-swipe-motion --travel "$PACKAGE_DIR" target/swipe-travel
```

Append `--baseline` to the Node command when measuring the earlier module. This reports missed destinations and position differences without requiring the new limits or the two-sided interruption check.
