# Releasing a short or long swipe

How far has the finger moved relative to the available row? Has the visible row had time to pick up speed? Asking both questions helps a short flick open the tray without throwing the face too far. A longer pull can still carry momentum immediately.

In the [SwiftUI recordings](swiftui/), four 76 pt pulls on an iPhone started slowly and four 128 pt pulls moved quickly after lift. The same two distances on iPad both moved slowly at first. The requested speeds differed but the operating system delivered the same 200 ms down-to-up interval, including the initial contact. At 100 pt, even repeated phone gestures differed. These observations motivated a continuous rule in [the Web component](../../../../../ports/web/swipe.mjs).

- Keep the existing 25 pt pickup and the same command thresholds. Ease a wide tray toward the finger over 150 ms. The short-tray transition still takes 84 ms.
- For a wide tray released early, restore the spring’s momentum over the interval from 33 to 50 ms after pickup, or as the finger’s travel past pickup increases from one eighth to one quarter of the row width. Use the more advanced of the two. A nearly stationary face starts gently.
- Leave the full-swipe command’s launch, hold timing, caught edge and custom spring policy alone. Verify [repeated catches](../../interrupt/README.md) separately.

## Replaying identical input in three engines

The [previous version](before.jsonl) was `glassloom-4e75ed0cb4922a1b`. The [updated version](after.jsonl) was `glassloom-d6739b7e5b8858a8`. The [test](../../../../../site/scripts/test-swipe-contact.mjs) replays the same [WKWebView input](baseline/) at both 60 and 120 Hz in both layout directions, with 402 and 820 CSS px rows matching the full-width portrait viewports. Each browser runs 192 cases. The [original 360 px fixture](../replay/README.md) remains a separate regression test.

Errors below are in CSS pixels against the native positions. Each cell shows the previous and updated values. The launch column compares positions at lift delivery. Each gesture contributes one mean absolute error in the next two columns. The last column gives the largest absolute error in any sample. There are 576 launches and 21,312 later samples per version.

| Pull and requested speed | Launch | First 100 ms | After 100 through 600 ms | Peak |
| --- | ---: | ---: | ---: | ---: |
| 80 pt at 600 pt/s | 7.53 → 5.86 | 5.66 → 5.05 | 1.25 → 0.96 | 16.69 → 13.60 |
| 100 pt at 900 pt/s | 5.85 → 2.97 | 2.65 → 2.46 | 0.50 → 0.46 | 11.49 → 7.25 |
| 120 pt at 1,100 pt/s | 10.30 → 9.77 | 7.34 → 8.59 | 1.14 → 1.41 | 25.33 → 19.97 |
| 76 pt at 1,250 pt/s | 2.49 → 2.04 | 12.58 → 2.15 | 4.71 → 0.73 | 23.84 → 8.52 |
| 100 pt at 1,600 pt/s | 5.68 → 4.82 | 17.88 → 8.87 | 6.33 → 3.13 | 43.11 → 22.27 |
| 128 pt at 2,000 pt/s | 12.36 → 12.17 | 25.05 → 12.95 | 6.97 → 2.46 | 50.34 → 27.97 |
| **All** | **7.37 → 6.27** | **11.86 → 6.68** | **3.48 → 1.52** | **50.34 → 27.97** |

Every replay landed at the intended stop without a command or observed backward step. The 120 pt pull at 1,100 pt/s had larger average errors after lift. Keep that case visible even though its peak error fell. These are scheduled frame callbacks with CSS animations sampled at native display times. Actual screen delivery remains unmeasured.

## Live simulator runs

On December 29, 2026, [XCTest](../../../../../reference/search-web/SwipeContactTests.swift) drove a SwiftUI List and a WKWebView in separate runs on iOS and iPadOS 27.3 simulators. The host was an M2 Max running macOS 27.3.1 with Xcode 27.3 (27C47). Each cell below compares mean absolute position error in points for the [previous](baseline/) and [updated](web/) Web builds. Each device contributed two openings and two closings per gesture. The [measurement protocol](../README.md#how-the-measurements-work) aligns traces by lift time and samples every 10 ms from 100 ms before lift through 600 ms after it. Each cell covers 284 positions per build.

| Pull and requested speed | iPhone 17 | iPad A16 |
| --- | ---: | ---: |
| 80 pt at 600 pt/s | 2.48 → 1.03 | 2.65 → 1.36 |
| 100 pt at 900 pt/s | 1.24 → 1.28 | 0.97 → 1.52 |
| 120 pt at 1,100 pt/s | 2.11 → 2.32 | 2.28 → 1.99 |
| 76 pt at 1,250 pt/s | 7.28 → 1.09 | 7.97 → 0.93 |
| 100 pt at 1,600 pt/s | 3.11 → 4.90 | 11.71 → 2.82 |
| 128 pt at 2,000 pt/s | 7.00 → 7.04 | 14.14 → 4.60 |
| **All** | **3.87 → 2.94** | **6.62 → 2.20** |

Across 48 gestures and 3,408 positions per build, mean error fell from **5.245 to 2.572 pt**. The first 100 ms starting at lift improved from 12.798 to 6.997 pt. Peak error fell from 50.18 to 32.65 pt. The largest movement between consecutive Web callbacks fell from 25.13 to 22.05 pt.

A smaller step can still mean worse tracking. At 900 pt/s the largest Web step decreased from 18.40 to 15.50 pt on iPhone and 18.36 to 16.27 pt on iPad. SwiftUI reached 17.14 and 18.99 pt respectively. Both Web means worsened at this speed. The most pronounced regression was the 100 pt pull at 1,600 pt/s on the phone. Retest this gesture with new input before extending the rule. These SwiftUI samples informed the tuning. Independent gestures, physical touch and presented frames still need verification.

The [first updated phone run](rejected/iPhone-17.json) exceeded the 65 ms callback gap limit with a 73 ms gap on gesture 11. The checker rejects it even though the row landed correctly. We repeated the entire phone sequence and used only the complete passing run in the table.

## Headless Inbox

The [current Inbox traces](inbox.jsonl) cover 24 strokes in Chromium at 390 × 520 across opaque rendering, software and hardware WebGPU, and software WebGL 2. All strokes opened the row. None reversed or exceeded the [16 px review threshold](../README.md#inspect-a-running-app). The largest step was 14.803 CSS px and the longest callback gap was 18.5 ms.

## Reproduce

From the repository root, run the [checker](../../../../../scripts/check-swipe-motion) and its regression tests against the archived measurements.

```sh
python3 scripts/check-swipe-motion --contact-sweep --check-recorded
python3 -m unittest scripts.test_webkit_swipe_speed
```

For new captures, set `PACKAGE_DIR` to the extracted `glassloom-web` directory, install the [browser dependencies](../../../../../docs/agent-inspection.md#first-replay) and close other VMs before running Xcode. The simulator command needs XcodeGen and both simulator profiles.

```sh
python3 scripts/check-swipe-motion --contact-sweep "$PACKAGE_DIR" target/contact-sweep-fresh
node site/scripts/test-swipe-contact.mjs "$PACKAGE_DIR"/glassloom-* --sweep
node evidence/verification/swipe-motion/contact/inbox.mjs > target/inbox.jsonl
```
