# Swipe buttons on phone and tablet

The Web row now keeps the whole action slot available to the finger while drawing separate rounded buttons. The [old strip](before/iPhone-17-light-web-trailing.png) filled in the 10 pt gaps in the [native row](before/iPhone-17-light-native-trailing.png). In the same light iPhone comparison the overlap of the painted Flag and Later silhouettes rose from 65.4% and 65.8% to **98.4% and 98.5%**. The mean absolute difference over the 402 × 90 pt row fell from 34.60 to 1.21 levels per sRGB channel.

## What changed on touch

On the first iPhone run, XCTest could find and hit Flag, but tapping it left the result at Waiting. The failure persisted with the revised appearance. The [rejected command receipt](rejected/iPhone-17-events.json) contains no action even though the [button was visible](rejected/iPhone-17-light-web-trailing.png). Adding document event tracing during diagnosis changed the result. The final [fixture](../../../../reference/search-web/SwipeAppearance.html) reports only from inside a successful command and installs no input tracing.

The [controller](../../../../ports/web/swipe.mjs) now focuses the action directly at primary touch down. Activation remains on click. In [eight browser-routed cancellations](browsers.jsonl) Chromium transferred focus on press without calling the command. After cancellation, Escape returned focus to the row. The iPhone and iPad replays delivered Flag and Pin once each per appearance. Both [phone](iPhone-17-events.json) and [tablet](iPad-A16-events.json) receipts show focus back on Message before the command ran. These observations establish behavior under the recorded inputs. The internal cause of WebKit's sensitivity to tracing remains unknown.

## Paired measurements

[One XCTest](../../../../reference/search-web/SwipeAppearanceTests.swift) opened a [SwiftUI List](../../../../reference/search-web/SwipeAppearance.swift) and a WKWebView in the same foreground app, in portrait on iOS and iPadOS 27.3 simulators. Each image shows both rows. Only the row under test is open. The host was macOS 27.3.1 (26C91), Xcode 27.3 (27C47), Apple M2 Max on December 29, 2026. The test used system default contrast and transparency and normal motion. Both rows have the same solid canvas, explicit action tints and 90 pt height. Each swipe starts at the horizontal center, holds for 120 ms, moves slowly by 125 pt left or 95 pt right and holds another 350 ms before release.

| Active row | Pin | Flag | Later | Largest painted edge difference |
| --- | ---: | ---: | ---: | ---: |
| iPhone 17, 3× [light](iPhone-17-light-web-trailing.png) | 98.6% | 98.4% | 98.5% | 0.67 pt |
| iPhone 17, 3× [dark](iPhone-17-dark-web-trailing.png) | 98.6% | 98.4% | 98.5% | 0.67 pt |
| iPad A16, 2× [light](iPad-A16-light-web-trailing.png) | 98.1% | 97.1% | 97.9% | 1 pt |
| iPad A16, 2× [dark](iPad-A16-dark-web-trailing.png) | 98.2% | 97.1% | 97.9% | 1 pt |

The [pixel check](../../../../scripts/verify-swipe-appearance.py) registers the full row by its original vertical center. It finds pixels within five levels of the action tint and fills holes left by the label on each scan line. It checks for visible white text separately. Overlap is intersection divided by union. Each action must reach 96% overlap, stay within 1 pt of each painted edge and have an accessible target of at least 44 × 44 pt. The Web targets range from 63 to 72 pt wide. Native Pin exposes 43 pt. The app supplies 63 px leading and 70.375 px trailing slots, chosen from the native measurements. The controller also accepts a single shared width. Remaining differences include corner curvature, letter shapes and fractional alignment.

## Related checks

- [The browser test](../../../../site/scripts/test-swipe-appearance.mjs) covered both reading directions and both edges in Chromium 161, Firefox 162 and WebKit 27.2. All 24 cases checked rendered gaps, keyboard focus, the visible focus ring, accessible button order and activation from the outer hit area. Light runs used normal motion and dark runs used reduced motion.
- [SwiftUI full swipes](../paired/README.md), [release motion](../contact/sweep/README.md), [repeated interruptions](../interrupt/README.md) and [input switching](../focus/README.md) cover the same controller. Retest the documented medium and fast tracking differences. The [Dispatch replay](../../../../site/scripts/test-dispatch.mjs) checks reversal and focus after archiving a message against the [desktop sequence](../../../interaction/dispatch/README.md). The host chooses the next row.
- This verifies the representative Web component. Physical touch latency, spoken announcements, long translated commands, desktop renderer comparisons and exact agreement during motion remain open.

## Reproduce

Run the archived check with Python, Pillow and NumPy. For a fresh run supply an extracted Web preview, install the site browser dependencies and use a new directory. Close other VMs before starting Xcode. XcodeGen and both simulator profiles are required.

```sh
python3 scripts/verify-swipe-appearance.py
node site/scripts/test-swipe-appearance.mjs "$PACKAGE_DIR"/glassloom-*
python3 scripts/check-swipe-appearance "$PACKAGE_DIR" target/swipe-buttons
python3 scripts/verify-swipe-appearance.py target/swipe-buttons
```
