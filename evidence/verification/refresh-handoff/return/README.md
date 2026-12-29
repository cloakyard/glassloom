# Returning to rest after a pull

A 100 pt pull at 260 pt/s triggered the [earlier browser control](../response/README.md) on iPad even though SwiftUI left the list alone. Repeating that distance at three speeds showed why a single fixed distance was insufficient. At 140 pt/s the iPad refreshed. At 260 and 480 pt/s it did not. The first part of the drag went into recognizing the gesture, and the distance consumed varied with how the moves arrived.

The [Web controller](../../../../ports/web/refresh.mjs) now accounts for pickup on larger touch layouts and gives the rows a spring return when the finger lifts. A new contact can catch a returning list without inheriting progress toward another request. The default release mode still allows a retreat to disarm a pull. The [integration example](../../../../ports/web/README.md#follow-a-finger-through-a-refresh) explains the opt-in elastic mode, pickup and threshold overrides.

## Direct simulator comparison

On December 29, 2026, [XCTest](../../../../reference/search-web/RefreshProbeTests.swift) pressed for 120 ms, dragged, held for 220 ms and lifted. It repeated the same sequence in a [SwiftUI ScrollView](../../../../reference/search-web/RefreshProbe.swift) and a [WKWebView](../../../../reference/search-web/RefreshProbe.html) with a 320 × 360 pt pane in portrait. The host was an M2 Max on macOS 27.3.1 with Xcode 27.3. Each 27.3 simulator ran separately. The live Web test used module glassloom-1e55c673ae23ec82. Only layout.css changed in the final glassloom-8d3aabab0de46661 package. The probe uses its own stylesheet.

| Input | [iPhone 17 SwiftUI](swiftui/iPhone-17.json) and [Web](web/iPhone-17.json) | [iPad A16 SwiftUI](swiftui/iPad-A16.json) and [Web](web/iPad-A16.json) |
| --- | --- | --- |
| 36, 64, 90, 94 or 96 pt at 260 pt/s | No action | No action |
| 98 or 100 pt at 260 pt/s | One refresh | No action |
| 102, 108, 120, 150, 220 or 290 pt at 260 pt/s | One refresh | One refresh |
| 80, 100 and 190 pt at 480 pt/s | Only 100 and 190 refresh | Only 190 refreshes |
| 100 pt at 140 pt/s | One refresh | One refresh |
| Refresh button, then a 112 pt upward pan | Refresh, then scroll | Refresh, then scroll |

All 38 actions agreed. Successful downward pulls activated before lift. The [grader](../../../../scripts/check-refresh-response) measures the presentation layer with CADisplayLink in SwiftUI and the actual row bounds with requestAnimationFrame in WebKit. It interpolates the native samples at the browser's elapsed times since lift over roughly 600 ms. The instant reset column measures the error a stationary row at zero would have at those same times.

| Return after lift | Browser samples | Mean error with instant reset | Mean error with spring | Largest remaining error |
| --- | ---: | ---: | ---: | ---: |
| iPhone 17 at 3× | 624 | 19.139 pt | 3.183 pt | 30.016 pt |
| iPad A16 at 2× | 623 | 17.950 pt | 2.463 pt | 27.040 pt |

All 34 returns moved toward rest without reversal. SwiftUI adjusts the content inset while its 180 ms refresh runs. The browser leaves loading presentation to the application. That difference can change the release height. The two runs also have separate clocks, input delivery and display callbacks. These captures cannot establish physical input latency, spinner appearance, spoken feedback or frame presentation on a device. A split pane or a different event rate can change pickup near the threshold.

## Replaying the same movements

The [browser test](../../../../site/scripts/test-refresh-return.mjs) feeds the recognized native pan positions with a fixed 10 px allowance to both controllers. It advances a controlled clock over 1,261 native frame times per engine. This isolates the return from input delivery. The earlier [travel test](../../../../site/scripts/test-refresh-response.mjs) separately uses a fixed pickup and disables the return to isolate the held pose.

| Normal motion in Chromium 161, Firefox 162 and WebKit 27.2 | [Earlier](before.json) | [Current](after.json) |
| --- | ---: | ---: |
| Correct decisions per engine | 33/34 | 34/34 |
| Mean absolute error | 17.952 pt | 1.098 pt |
| Largest error | 150.670 pt | 24.452 pt |
| Mean after normalizing both curves to the same release height | — | 0.415 pt |

Each engine also tested cancellation, destruction, resize, page freeze, removal, a second contact and a long gap between frames. The controller queued at most one frame at a time and stopped callbacks at rest. Reduced motion returned immediately and queued no frames.

## Reproduce

With the site dependencies and Playwright browsers installed, the first two checks use saved inputs. For fresh simulator captures use XcodeGen, an extracted Web preview and new output directories.

```sh
scripts/check-refresh-response --motion --check-recorded
node site/scripts/test-refresh-return.mjs
scripts/check-refresh-response --motion --swiftui target/native-return
scripts/check-refresh-response --motion --web target/web-return --package target/unpacked/glassloom-web --reference target/native-return
```

Pass an extracted module directory from revision `0c7fda42b` followed by `--baseline` to the browser test to measure the earlier instant reset.
