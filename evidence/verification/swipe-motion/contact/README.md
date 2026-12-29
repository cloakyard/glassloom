# Swipe tracking from contact to rest

The Web row now eases into a short pull across a wide action tray. It follows the finger more directly when the first packet already covers most of the tray. When the finger lifts partway through pickup, the release carries some of the edge’s catch-up speed. A queued move cannot rewind an interval the user has already seen.

All 24 two-action gestures opened or closed as intended on both Web builds. Neither ran an action. Across 1,704 positions per build, the mean absolute distance from the SwiftUI row fell from **4.69 to 3.47 points**. That includes the last 100 ms before release, which went from 3.81 to 1.17 points. The first 100 ms from lift went from 11.89 to 7.80 and the remaining 500 ms went from 3.45 to 3.07.

## Live simulator results

Each row combines two openings and two closings, or 284 positions. The errors compare a [SwiftUI List](swiftui/) with [Web before](baseline/) and [Web after](web/). A step is the largest distance between consecutive recorded callbacks, without resampling. The callbacks can be more than one display interval apart.

| Simulator | Requested pt/s | Mean error before → after | Peak error before → after | Largest step SwiftUI / before / after |
| --- | ---: | ---: | ---: | ---: |
| iPhone 17 | 500 | 2.08 → 0.95 | 12.80 → 7.50 | 13.48 / 15.95 / 12.26 |
| iPhone 17 | 900 | 2.25 → 1.66 | 20.99 → 20.89 | 15.84 / 17.95 / 20.19 |
| iPhone 17 | 1,600 | 4.66 → 4.07 | 34.87 → 29.58 | 19.06 / 15.32 / 12.53 |
| iPad A16 | 500 | 2.09 → 1.41 | 11.90 → 7.24 | 12.97 / 12.63 / 14.36 |
| iPad A16 | 900 | 2.51 → 0.95 | 27.37 → 17.23 | 17.71 / 18.04 / 19.04 |
| iPad A16 | 1,600 | 14.53 → 11.79 | 60.20 → 45.22 | 13.09 / 16.28 / 12.48 |

The fastest iPad gestures still start moving too soon on Web. Medium-speed swipes have larger maximum steps on both devices. On iPhone, the largest movement across the release handler at 900 pt/s rose from 5.48 to 11.06 points. The end position alone would hide these differences. The [controlled browser replay](replay/README.md) keeps the Web input packets fixed to separate a change in the curve from differences in delivery. The [delayed-move test](../late-move/README.md) isolates moves that arrive behind a frame already shown.

## How the measurements work

- On December 29, 2026, [one XCTest](../../../../reference/search-web/SwipeContactTests.swift) drove a SwiftUI List and a [WKWebView row](../../../../reference/search-web/SwipeContact.html) on separate iOS and iPadOS 27.3 simulators. Each press lasted 120 ms before a 100 pt pull. The sequence used three requested speeds, then repeated them in reverse order. The two actions spanned 140.75 pt, with full swipe disabled.
- Each event contains input time, observed time and finger x. Each frame contains observation time and row x. Time is in milliseconds since the first contact. The [native probe](../../../../reference/search-web/Swipe.swift) samples the presentation layer from a display link. The Web fixture reads the bounding box from animation callbacks and immediately before and after release handling. These are observations of the row position. Display scanout and physical touch latency remain unmeasured.
- Compare one CSS pixel to one point after subtracting the native leading inset of 16 pt on iPhone and 20 pt on iPad. Use each gesture’s lift timestamp as zero. Linearly interpolate at 10 ms intervals from −100 through +600 ms inclusive. No fitted offset or time scaling is applied. The [checker](../../../../scripts/check-swipe-motion) validates duration, movement, observation coverage, landing, action availability and Web direction before comparing positions. The fixed replay uses delivery time and the native callback schedule, so its errors answer a different question.
- Web builds were `glassloom-4c19128f4a2a2198` and `glassloom-4e75ed0cb4922a1b`. The same native observations were used for both. Two repetitions per direction are a small sample. These captures guided the tuning and do not establish parity on unseen gestures.

## Inspect a running app

All 48 [Inbox swipes](inbox.jsonl) opened the intended command tray. **24 of 24 before and zero of 24 after** exceeded the 16 CSS px step threshold in the [same 100 px touch stroke](../../inspection-motion/replay.jsonl). The median of each stroke’s largest step fell from 20.09 to 15.67 px. No stroke moved backward or drifted back by more than 0.5 px relative to the row. The longest callback gap went from 19.0 to 18.7 ms.

| Chromium 161.0.8219.4 | Swipes per build | Maximum step before → after (CSS px) |
| --- | ---: | ---: |
| Opaque | 6 | 20.86 → 15.84 |
| Software WebGPU | 6 | 20.41 → 15.86 |
| Hardware WebGPU | 6 | 20.34 → 15.91 |
| Software WebGL 2 | 6 | 25.91 → 15.81 |

The [driver](inbox.mjs) dispatched three strokes per launch on a 390 × 520 viewport and reversed build and renderer order in round two. It used the [directional trace](../../../../docs/agent-protocol.md#find-jumps-and-delayed-callbacks) on both builds, with a physical leftward direction and the parent as the reference. It measured actual headless callbacks on an M2 Max running macOS 27.3.1 with other test work in progress. The 16 px threshold flags large steps for review. It is specific to this stroke and cadence. These observations say nothing about the cost of a physically presented frame.

## Reproduce

Run the archived comparison from the checkout root with Python 3. The fresh capture needs Xcode, XcodeGen and the two 27.3 simulators, with other VMs closed. Supply the extracted Web directory and a new location for traces.

```sh
python3 scripts/check-swipe-motion --contact --check-recorded
python3 -m unittest scripts.test_webkit_swipe_speed
python3 scripts/check-swipe-motion --contact "$PACKAGE_DIR" target/contact-fresh
```

For headless Inbox, install the [inspection dependencies](../../../../docs/agent-inspection.md#first-replay). Run the current build alone or pass the path to a checkout of `d97869c23` with the same browser dependencies for a paired run.

```sh
node evidence/verification/swipe-motion/contact/inbox.mjs > target/contact-inbox.jsonl
```
