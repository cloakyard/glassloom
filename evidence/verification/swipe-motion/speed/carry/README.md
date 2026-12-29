# Swiping through a stop and catching the row

A tray with one action has less room to move than a tray with two. In the [previous comparison](../README.md), a fast swipe could lose its momentum as the finger passed the open stop. The [Web row](../../../../../ports/web/swipe.mjs) now uses the available width to blend two damped responses. They share one exponential per sample. The finger determines which action is available. The visible edge determines where the return starts. At the turning point the action tray clips to the moving face.

## Replaying the same pointer events

The [browser test](../../../../../site/scripts/test-swipe-speed.mjs) feeds recorded WebKit pointer packets to the packaged controller in Chromium, Firefox and WebKit. It pauses the browser animations at each SwiftUI sample time, then measures the rendered row. These are position comparisons on a shared timeline. They cannot measure display latency or dropped frames.

Each moving release was replayed in both reading directions. One CSS pixel corresponds to one point in the simulator fixture. Errors are absolute horizontal distances from the native row in points. The columns compare [the previous preview](previous.jsonl) (`glassloom-2e454ccb88680dbd`) with [the revised preview](final.jsonl) (`glassloom-44341177cfcad398`).

| Actions | Width in CSS px | Moving positions | Mean before | Mean now | Peak before | Peak now |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Later | 75.5 | 8,400 | 1.66 | 1.18 | 24.83 | 18.15 |
| Remind Me | 111.75 | 8,316 | 1.85 | 1.19 | 30.41 | 19.69 |
| Later and Flag | 140.75 | 5,562 | 0.83 | 0.83 | 9.13 | 9.13 |

The packets come from [Later](../single/baseline/), [Remind Me](../wide/baseline/) and [Later and Flag](../baseline/). The first and third sets predate the previous preview. All three widths informed the tuning. In particular, an early attempt missed the wider action by nearly 28 pt during a fast swipe. The revised response allows up to 84 ms for pickup on short trays and limits how much motion transfers at release.

- At the furthest stretch, 72 opening and 72 closing contacts caught the moving row within 0.1 CSS px of its previous position. Hit testing found the exposed action on opening. The opposite edge stayed inactive on closing. Cancelling restored the committed destination. The baseline mode skips these checks.
- The [held-pull replay](../../../../../site/scripts/test-swipe-motion.mjs) compared 11,004 positions with a maximum error of 1.13 pt rounded up. Normal motion, reduced motion and a zero-duration spring ran in both directions. Only normal motion contributes to the position comparisons.
- In each normal-motion sweep, the two-action row read its width once and made zero writes to the action width variable during the measured drag. These counters measure requests by the controller. Physical frame delivery remains unmeasured.

## The transition to a hold

After a burst of two moves, lift at 99, 100 and 101 ms after the last move. Compare the first visible position of each return with its neighbor 1 ms away. The table shows the largest separation over both opening and closing in six browser and direction combinations, in CSS pixels.

| Tray | Previous | [First revision](intermediate.jsonl) | Revised |
| --- | ---: | ---: | ---: |
| Later | 5.37 | 11.07 | 0.37 |
| Remind Me | 8.38 | 15.37 | 0.43 |
| Later and Flag | 10.50 | 10.50 | 0.35 |

The first revision (`glassloom-1889d6776f3aee89`) improved the moving releases but made this discontinuity worse on short trays. At 100 ms the controller switched to the finger position while the visible row was still catching up. Holding now changes the return timing while preserving the visible position. The test rejects a separation of 1.5 px or more. This is a continuity check independent of the SwiftUI recordings.

## Live simulator replay

The same [XCTest gestures](../../../../../reference/search-web/SwipeSpeedTests.swift) drove a [SwiftUI List](../../../../../reference/search-web/Swipe.swift) and a [WKWebView](../../../../../reference/search-web/SwipeRow.html) on 27.3 simulators in portrait. Each device receives 48 moving releases at three speeds and seven held pulls. The new Remind Me action travels −74, 71, −117, 111, −170 and 158 pt at each speed. SwiftUI opened to about 111.67 pt on the phone and 112 pt on the tablet. The Web fixture uses 111.75 CSS px on both.

The [checker](../../../../../scripts/check-swipe-motion) compares both Web builds at 10 ms intervals from lift through 600 ms without shifting the clock. An interval between observations longer than 65 ms excludes the affected positions from both builds. Each gesture must retain at least 36 of 61 positions. Unlike the fixed browser replay, these trials include variations in touch delivery and frame sampling.

| Tray | Simulator | Moving positions | Mean before | Mean now | Peak before | Peak now |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Later | iPhone 17 · [SwiftUI](../single/swiftui/iPhone-17.json) · [Before](../single/web/iPhone-17.json) · [Now](single/iPhone-17.json) | 1,081 | 1.67 | 1.09 | 26.18 | 10.66 |
| Later | iPad A16 · [SwiftUI](../single/swiftui/iPad-A16.json) · [Before](../single/web/iPad-A16.json) · [Now](single/iPad-A16.json) | 1,072 | 1.64 | 1.20 | 23.25 | 15.91 |
| Remind Me | iPhone 17 · [SwiftUI](../wide/swiftui/iPhone-17.json) · [Before](../wide/baseline/iPhone-17.json) · [Now](../wide/web/iPhone-17.json) | 1,098 | 1.90 | 1.25 | 30.31 | 19.72 |
| Remind Me | iPad A16 · [SwiftUI](../wide/swiftui/iPad-A16.json) · [Before](../wide/baseline/iPad-A16.json) · [Now](../wide/web/iPad-A16.json) | 1,098 | 1.52 | 0.92 | 16.67 | 8.12 |
| Later + Flag | iPhone 17 · [SwiftUI](../swiftui/iPhone-17.json) · [Before](../web/iPhone-17.json) · [Now](paired/iPhone-17.json) | 732 | 0.88 | 0.82 | 8.48 | 8.41 |
| Later + Flag | iPad A16 · [SwiftUI](../swiftui/iPad-A16.json) · [Before](../web/iPad-A16.json) · [Now](paired/iPad-A16.json) | 732 | 0.79 | 0.74 | 8.57 | 8.57 |

All 110 releases reached the expected destination without invoking an action. The Later series excluded 17 positions on the first iPhone release, 18 on the first iPad release and eight on the 14th iPad release. The other 107 gestures had full coverage. For the seven holds per device, the revised mean and peak were 0.19 and 1.64 pt on the phone and 0.26 and 1.61 pt on the tablet. The tablet hold peak was previously 1.58 pt.

The packaged module matched both local ZIP builds (SHA-256 `92a5f2cf84ad87ae5f360c4f8cf76b0c178f54c47b423ad022f86989938fe830`). Replaying the extracted ZIP produced identical browser swipe and share reports. These runs used macOS 27.3.1, Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 on December 29, 2026.

### How much does SwiftUI vary?

A second native capture of Remind Me reached the same destinations for all 36 gestures. Across 1,098 positions per device, the [second iPhone run](../wide/repeat/iPhone-17.json) differed from the first by 1.28 pt on average and 25.59 pt at peak. The largest distance occurred 70 ms after lifting during the fast 71 pt closing pull. The [second iPad run](../wide/repeat/iPad-A16.json) differed by 0.47 pt on average and 11.98 pt at peak. The first native series remains the reference throughout. No variation was subtracted from the Web errors.

Full-swipe activation was disabled for the comparisons. Physical input, fast reversals across opposing actions, other tray widths and end-to-end frame timing remain open.

## Repeat the checks

From the repository root, check the saved trials without Xcode.

```sh
python3 scripts/check-swipe-motion --single-speed --check-recorded
python3 scripts/check-swipe-motion --wide-speed --check-recorded
python3 scripts/check-swipe-motion --speed --check-recorded
python3 -m unittest scripts.test_webkit_swipe_speed
```

Install the [browser dependencies](../../../../../docs/agent-inspection.md#first-replay). Set `PACKAGE_DIR` to the extracted `glassloom-web` directory. The browser test accepts the module inside that directory. Append `--speed-baseline` when collecting errors from an older version.

```sh
node site/scripts/test-swipe-motion.mjs "$PACKAGE_DIR"/glassloom-*
node site/scripts/test-inspect-inbox.mjs
```

With Xcode, XcodeGen and the 27.3 simulator runtime installed, use a fresh output directory for each capture. The first command runs the three Web layouts on one simulator at a time against saved native references. The second records a new native and Web comparison for Remind Me.

```sh
python3 scripts/check-swipe-motion --speed-suite "$PACKAGE_DIR" target/swipe-all
python3 scripts/check-swipe-motion --wide-speed "$PACKAGE_DIR" target/swipe-remind
```
