# Swipe actions that follow a second drag

A list row now settles into its open or closed position with the same [spring sampler](../../../ports/web/menu-motion.mjs) used for presentations. The [controller](../../../ports/web/swipe.mjs) moves the row and clips the action tray together. A new press catches the visible edge, even halfway through a return. Keyboard focus on an action completes the reveal immediately. A closing tray cannot run an action. Reduce Motion and a zero duration skip the spring.

See the [extended comparison](travel/README.md) for the revised short-pull threshold, resistance at both stops and release timing after a hold.

## Compare with SwiftUI

On December 29, 2026, XCTest dragged a [SwiftUI List](../../../reference/search-web/Swipe.swift) and the [packaged Web row](../../../reference/search-web/SwipeRow.html) on iPhone 17 and iPad A16 simulators running 27.3 on macOS 27.3.1. Both used one trailing action with full swipe disabled. Each [native drag](../../../reference/search-web/SwipeTests.swift) and [Web drag](../../../reference/search-web/SwipeRowTests.swift) began at x = 206 pt, moved slowly and held for 450 ms before release.

With a 60 pt opening drag, SwiftUI moved 35 pt before release. With a 56 pt closing drag, it moved 31 pt. A 24 pt pull from rest left the native row still. Web touch now reserves those first 25 CSS pixels on a fresh pull. Grabbing a moving row skips that distance. Mouse and pen pickup stay unchanged.

The first Web build (`glassloom-9a0efc4583968844`) already had the new spring, with direct touch tracking. The revision (`glassloom-8c471841db215c12`) adds the measured pickup and counts a closing pull from the open stop. The fixture uses a 75.5 px action slot to match the native row. The library still defaults to 88 px and allows the app to choose the width.

| Simulator and input | Error at lift, first → revised | Mean position error, first → revised | Revised peak |
| --- | ---: | ---: | ---: |
| iPhone · open 60 pt | 25 → 0 | 9.05 → 2.33 | 6.28 |
| iPhone · close 56 pt | 24.83 → 0.17 | 9.07 → 2.37 | 6.71 |
| iPhone · short pull 24 pt | 24 → 0 | 6.67 → 0 | 0 |
| iPad · open 60 pt | 25 → 0 | 8.93 → 2.23 | 6.25 |
| iPad · close 56 pt | 25 → 0 | 9.00 → 2.28 | 6.07 |
| iPad · short pull 24 pt | 24 → 0 | 6.29 → 0 | 0 |

Values are in points, using one CSS pixel per point at this viewport scale. The [comparison](../../../scripts/check-swipe-motion) interpolates both traces every 10 ms from lift through 600 ms without aligning their first moving frames. Native samples use a display link and the presentation layer. Web samples use the visible bounding rectangle at pointer release and animation callbacks. The Web row started returning sooner. Frame sampling can miss intermediate positions, especially under load. The three gestures measure the same paths used to choose the response. Faster swipes, variable widths, longer action lists, device presentation latency and physical touch remain unverified.

| Traces | Native | First Web | Revised Web |
| --- | --- | --- | --- |
| iPhone 17 | [SwiftUI](swiftui/iPhone-17.json) | [Direct](initial/iPhone-17.json) | [Pickup](web/iPhone-17.json) |
| iPad A16 | [SwiftUI](swiftui/iPad-A16.json) | [Direct](initial/iPad-A16.json) | [Pickup](web/iPad-A16.json) |

## Inspect the spring separately

The [browser replay](../../../site/scripts/test-swipe-motion.mjs) pauses both Web Animations effects and sets their time to the recorded display sample minus 33⅓ ms. This isolates the curve from the initial interval before visible SwiftUI motion. The [18 browser cases](browsers.jsonl) include mirrored layouts, reduced motion and zero duration in Chromium, Firefox and WebKit. Across 918 sampled positions the greatest curve difference was 0.77 pt. The replay also checks hit testing beside the clipping edge, reengagement, keyboard takeover, cancellation, detached actions and teardown. It uses scripted pointer events. The Dispatch showcase separately passed mouse and keyboard replay in light and dark modes in all three browsers and emulated touch in Chromium.

From the repository root, with the site dependencies installed, replay the saved simulator traces and test a clean build. The final command requires Xcode, XcodeGen, the 27.3 simulator runtime and a new output directory. It runs one simulator at a time.

```sh
python3 scripts/check-swipe-motion --check-recorded
node ports/web/build.mjs target/swipe-web
node site/scripts/test-swipe-motion.mjs target/swipe-web/glassloom-*
python3 scripts/check-swipe-motion target/swipe-web target/swipe-sim
```
