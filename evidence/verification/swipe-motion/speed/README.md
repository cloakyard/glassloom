# Swipe speed and action trays

The [follow-up comparison](carry/README.md) adds a wider single action, measures catching a row at its furthest stretch and checks the transition from a swipe to a hold.

Release a row while it is moving and the visible edge can trail the finger. The previous [Web row](../../../../ports/web/swipe.mjs) jumped to the finger position at lift, then settled as if the row had stopped. It now uses the finger to decide which actions are available and carries the visible motion into the return. The inner button's color continues across an extended tray.

## Simulator replay

The same [XCTest](../../../../reference/search-web/SwipeSpeedTests.swift) drove a [SwiftUI List](../../../../reference/search-web/Swipe.swift) and a [packaged WKWebView row](../../../../reference/search-web/SwipeRow.html) on iPhone 17 and iPad A16 simulators running 27.3 in portrait. The Web builds were `glassloom-6aea22b6140638f7` and `glassloom-2e454ccb88680dbd`. The extracted preview matched the module under test. The Web results include trusted touch events, button labels, final focus eligibility of the tray and action callbacks. The SwiftUI reference measures position only.

- **Two actions.** “Later” and “Flag” occupy 140.75 CSS px together. Seven 450 ms holds precede four moving pulls at each XCTest speed. The four pulls travel −61, 57, −142 and 128 pt. These traces informed the response.
- **One action.** “Later” occupies 75.5 CSS px. A second series uses six other distances at each speed, −43, 47, −91, 87, −153 and 135 pt. The last two pulls cross the open and closed stops. This checks how well the same response works at a different width. The examples disable full-swipe activation.

Each table gives absolute horizontal error in points. One CSS px corresponds to one point in this fixture. **Moving** combines the three speeds and excludes holds. The [checker](../../../../scripts/check-swipe-motion) compares the presentation layer with the Web row's bounding box every 10 ms from lift through 600 ms, without shifting the time axis. It uses the first observed position at lift and interpolates only between nearby samples. It excludes intervals longer than 65 ms from both builds, requires at least 36 of 61 positions per gesture and rejects out-of-order speed groups. The position counts reflect those exclusions.

### iPhone 17 · Two actions

[SwiftUI](swiftui/iPhone-17.json) · [Before](baseline/iPhone-17.json) · [After](web/iPhone-17.json)

| Release | Positions | Mean before | Mean after | Peak before | Peak after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Held | 427 | 0.19 | 0.19 | 1.92 | 1.95 |
| Slow | 244 | 1.98 | 0.39 | 12.64 | 2.05 |
| Default | 244 | 2.81 | 0.95 | 29.08 | 8.10 |
| Fast | 244 | 4.05 | 1.29 | 36.59 | 8.48 |
| Moving | 732 | 2.95 | 0.88 | 36.59 | 8.48 |

### iPad A16 · Two actions

[SwiftUI](swiftui/iPad-A16.json) · [Before](baseline/iPad-A16.json) · [After](web/iPad-A16.json)

| Release | Positions | Mean before | Mean after | Peak before | Peak after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Held | 427 | 0.26 | 0.26 | 1.90 | 1.58 |
| Slow | 244 | 2.09 | 0.42 | 13.56 | 3.14 |
| Default | 244 | 2.56 | 0.77 | 29.41 | 8.57 |
| Fast | 244 | 3.50 | 1.17 | 30.06 | 5.58 |
| Moving | 732 | 2.72 | 0.79 | 30.06 | 8.57 |

### iPhone 17 · One action

[SwiftUI](single/swiftui/iPhone-17.json) · [Before](single/baseline/iPhone-17.json) · [After](single/web/iPhone-17.json)

| Release | Positions | Mean before | Mean after | Peak before | Peak after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Slow | 345 | 1.02 | 0.61 | 14.79 | 4.62 |
| Default | 366 | 2.04 | 1.15 | 28.46 | 6.79 |
| Fast | 366 | 4.93 | 3.22 | 61.83 | 26.18 |
| Moving | 1077 | 2.70 | 1.68 | 61.83 | 26.18 |

### iPad A16 · One action

[SwiftUI](single/swiftui/iPad-A16.json) · [Before](single/baseline/iPad-A16.json) · [After](single/web/iPad-A16.json)

| Release | Positions | Mean before | Mean after | Peak before | Peak after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Slow | 350 | 0.79 | 0.46 | 13.04 | 4.40 |
| Default | 366 | 2.31 | 1.20 | 30.51 | 7.98 |
| Fast | 365 | 4.62 | 3.23 | 53.59 | 23.25 |
| Moving | 1081 | 2.60 | 1.64 | 53.59 | 23.25 |

All 74 Web gestures per build reached the expected destination without invoking an action. The two-action comparisons retained every position. The single-action series has gaps in the first release on each simulator and at the end of one iPad pull. The longest gap was 214 ms. The fast single-action releases still have the largest errors. The measurements describe position after lift and cannot establish input latency or dropped-frame behavior.

## Identical input across browsers

The [browser test](../../../../site/scripts/test-swipe-speed.mjs) replays the earlier WKWebView touch packets in both reading directions with synthetic timestamps. It pauses the row and tray animations at the recorded SwiftUI sample times. Each moving position is compared directly with the native frame. This isolates the animation from variation between XCTest runs. The host was an M2 Max with macOS 27.3.1 (26C91), Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2.

| Tray | Positions | [Previous mean](previous.jsonl) | [Current mean](browsers.jsonl) | Previous peak | Current peak |
| --- | ---: | ---: | ---: | ---: | ---: |
| Later and Flag | 5,562 | 3.03 | 0.83 | 36.64 | 9.13 |
| Later | 8,400 | 2.89 | 1.66 | 61.85 | 24.83 |

The two-action hold stayed within 1.64 pt. The earlier [single-action hold check](../travel/README.md) stayed within 1.13 pt across 11,004 positions. The test also checks that batched and separate pointer moves launch within 0.05 px of each other at lift and 80 ms later. Cancelling a swipe, opening a tray from the host or removing a row stops pending updates.

During a 42-move pull on a previously shown tray, the row requested its width once instead of 42 times. Writes of the action slot width fell from 41 to zero. These are JavaScript operation counts. Browser layout cost, frame pacing, physical touch latency and native full-swipe timing still need separate measurements.

## Reproduce

From the repository root with the [browser dependencies](../../../../docs/agent-inspection.md#first-replay) installed, set `PACKAGE_DIR` to the extracted `glassloom-web` directory.

```sh
python3 scripts/check-swipe-motion --speed --check-recorded
python3 scripts/check-swipe-motion --single-speed --check-recorded
python3 -m unittest scripts.test_webkit_swipe_speed
node site/scripts/test-swipe-motion.mjs "$PACKAGE_DIR"/glassloom-*
```

Append `--speed-baseline` to the Node command to measure the preceding module. To collect new traces, use Xcode, XcodeGen and the 27.3 simulator runtime. Run these commands sequentially with unused output directories. Each runs one simulator at a time.

```sh
python3 scripts/check-swipe-motion --speed "$PACKAGE_DIR" target/swipe-speed
python3 scripts/check-swipe-motion --single-speed "$PACKAGE_DIR" target/swipe-single-speed
```
