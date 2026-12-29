# Fast releases with two swipe actions

On a 360 pt SwiftUI List row, a 213 pt pull revealed Later and Flag. A 214 pt pull ran Later, even when a fast release left the moving face more than 30 pt behind the finger. The [Web row](../../../../ports/web/swipe.mjs) now uses the finger to select the command and the spring to position the face. Crossing the threshold shows only the outside command. The row carries its speed through lift and slows as it stretches beyond the threshold. The action stays visible and inert during the return.

## SwiftUI and WKWebView

On December 29, 2026, [one XCTest sequence](../../../../reference/search-web/SwipeFullTests.swift) drove a [SwiftUI List](../../../../reference/search-web/SwipeFull.swift) and the [packaged Web control](../../../../reference/search-web/SwipeFull.html) in portrait on iPhone 17 and iPad A16 simulators running 27.3 on macOS 27.3.1. Each row had two actions on each edge. Only Later could run on full swipe. The Web tray occupied 140.75 CSS pixels, with one CSS pixel per point. All Web releases were trusted touch events.

Each device used 16 pulls held for 450 ms, then the same nine unpaused pulls at default and fast XCTest velocities. The first 24 pt pull stayed below pickup. It supplies the origin and a stationary check on every observed frame. A cold WebKit start left a 265 ms gap in that first iPhone baseline. Neither build gets a motion score for calibration.

| Simulator | Release | Positions | Mean error before → after | Peak before → after |
| --- | --- | ---: | ---: | ---: |
| iPhone 17 | Held | 915 | 0.45 → 0.46 | 2.88 → 3.38 |
| iPhone 17 | Default | 549 | 3.59 → 1.16 | 25.28 → 6.99 |
| iPhone 17 | Fast | 549 | 4.75 → 1.44 | 36.00 → 11.16 |
| iPad A16 | Held | 908 | 0.46 → 0.47 | 2.90 → 3.57 |
| iPad A16 | Default | 549 | 3.59 → 1.15 | 29.40 → 8.43 |
| iPad A16 | Fast | 549 | 4.71 → 1.65 | 36.90 → 13.52 |

All 68 decisions matched in both builds, with 16 calls on each device. Mean position error for held pulls increased by 0.01 pt on each device. One recording gap during the iPad’s held 300 pt pull excluded seven positions from both builds.

Errors are absolute horizontal distances in points. The [checker](../../../../scripts/check-swipe-motion) compares the SwiftUI presentation layer and Web bounding rectangle every 10 ms from lift through 600 ms. It uses the same timeline for both builds and skips gaps longer than 65 ms. The measurements include callback scheduling and sampling differences. A separate check compares the command, open state, visible buttons, inert state and active animations at rest.

| Device | SwiftUI | Before | After |
| --- | --- | --- | --- |
| iPhone 17 | [List](swiftui/iPhone-17.json) | [Direct tracking](baseline/iPhone-17.json) | [Moving return](web/iPhone-17.json) |
| iPad A16 | [List](swiftui/iPad-A16.json) | [Direct tracking](baseline/iPad-A16.json) | [Moving return](web/iPad-A16.json) |

## Same contact history in three browsers

The [browser replay](../../../../site/scripts/test-swipe-full.mjs) sent the recorded baseline WebKit moves to Chromium, Firefox and WebKit on macOS. It paused the animations at each SwiftUI sample. Across 10,458 positions from unpaused releases in both reading directions, mean absolute error fell from 3.28 to 1.11 pt. Peak error fell from 36.90 to 14.36 pt. The [previous build](paired-before.jsonl) was `glassloom-bd75b24f1af5aa2a`. The [revised build](paired-results.jsonl) was `glassloom-4d8e94c89bc4dd3d`.

- Both builds chose the expected action and destination on all 816 releases including reduced motion. Reduced motion skipped the spring.
- Replaying the revised build with all moves coalesced into one packet preserved all 408 normal-motion decisions and paths within 0.1 CSS px. Interrupting 192 committed returns caused zero additional calls.
- The [one-action replay](full-results.jsonl) also passed all 816 decisions and 198 interrupted returns. Clicking an obsolete action or using a shortcut on a changed, hidden or disabled command had run an unintended callback in [84 of 84 attempts](full-before.jsonl). The new count was zero. All 24 fresh commands still worked. Tests used in-memory callbacks.

The same native traces informed the tuning. Web runs the callback at lift. SwiftUI can deliver it later. These results leave physical touch, haptics, screen reader gestures, presentation latency, flick reversals and other tray widths open.

## Reproduce

From the repository root, run the offline checks first. With the [browser dependencies](../../../../docs/agent-inspection.md#first-replay) installed, set `PACKAGE_DIR` to the extracted `glassloom-web` directory. The last command needs Xcode, XcodeGen, the 27.3 simulator runtime and a new output path. It creates and removes one simulator at a time.

```sh
python3 scripts/check-swipe-motion --paired-full --check-recorded
python3 -m unittest scripts.test_webkit_swipe_speed
node site/scripts/test-swipe-full.mjs "$PACKAGE_DIR"/glassloom-* --paired
node site/scripts/test-swipe-full.mjs "$PACKAGE_DIR"/glassloom-*
python3 scripts/check-swipe-motion --paired-full "$PACKAGE_DIR" target/paired-replay
```
