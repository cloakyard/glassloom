# When a swipe should run an action

On a 360 pt SwiftUI List row, pulling 213 pt and holding exposed Later. A 214 pt pull ran it. The [previous Web controller](before.jsonl) needed 259 CSS px to run it, then snapped the row closed. A gesture could also commit an action that changed while the user held the row.

The [revised controller](../../../../ports/web/swipe.mjs) uses a shared rule for touch. After 25 px of pickup, arm at 52.5% of the available row width or the full tray width, whichever is larger. The edge now resists extra travel with the same power curve as other swipe rows. A row that stays mounted after activation springs back to its resting position. Its buttons remain inert while it closes.

The first action on an edge must opt in with `fullSwipe: true`. On destructive actions that need a separate tap, leave full swipe disabled. Mouse and pen keep their 65% threshold. A developer-supplied `fullThreshold` overrides the fraction on all inputs and preserves direct travel. See the [Web guide](../../../../ports/web/README.md).

## Live SwiftUI and WKWebView

We used [one XCTest sequence](../../../../reference/search-web/SwipeFullTests.swift) with a [SwiftUI List](../../../../reference/search-web/SwipeFull.swift) and a [packaged Web row](../../../../reference/search-web/SwipeFull.html) on iPhone 17 and iPad A16 simulators running 27.3 in portrait. Each row has one Later action on each edge. The callbacks record which edge fired. Each pull starts with 120 ms of contact and holds the final position for 450 ms. A fresh row or a reset separates trials. The native captures used two batches per device, the first 18 distances and the 16 boundary checks. The Web run used one batch of 34 per device.

| Simulator | SwiftUI | WKWebView | Matching releases | Full actions | Measured positions | Mean error | Peak error | Max error at lift |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| iPhone 17 | [List](swiftui/iPhone-17.json) | [Web](web/iPhone-17.json) | 34/34 | 17 | 2,056 | 0.45 | 3.42 | 0.13 |
| iPad A16 | [List](swiftui/iPad-A16.json) | [Web](web/iPad-A16.json) | 34/34 | 16 | 2,053 | 0.58 | 4.31 | 0.00 |

The [checker](../../../../scripts/check-swipe-motion) compares position every 10 ms from lift through 600 ms. It subtracts the native resting position and measures absolute error in points. One point equals one CSS px in this fixture. It skips intervals between samples longer than 65 ms and rejects a gesture with fewer than 36 positions. It excluded 18 positions on the first iPhone pull and 14 on the first iPad pull, both below pickup, plus seven during the 278 pt iPad pull.

The phone uses 360 and 300 pt rows. The tablet uses 360 and 540 pt rows. The narrower row armed at a 183 pt pull. On the wider row 303 pt revealed Later and 312 pt ran it. Those observations support the same width rule. Only the 360 pt boundary was tested with consecutive 1 pt steps. These measurements describe the observed releases. They do not establish the internal SwiftUI implementation.

## Browser comparison

The [browser replay](../../../../site/scripts/test-swipe-full.mjs) supplied the native displacements to Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 on macOS 27.3.1 (December 29, 2026). It uses synthetic pointer events in both reading directions under normal and reduced motion. The simulator trials above used trusted WebKit touch events. Only the browser tests mirror the row for right-to-left text.

| Check | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Correct side, action, open state and eligibility | 564/816 | 816/816 |
| Full action callbacks out of 396 expected | 144 | 396 |
| Mean error across 19,608 sampled positions | 27.14 pt | 0.45 pt |
| Peak position error | 211.60 pt | 4.32 pt |
| Action triggered after the host replaced it | 12 | 0 |
| Changed callback on the same action executed | 12 | 0 |
| Action triggered by crossing the threshold only on lift | 12 | 0 |

The builds were `glassloom-44341177cfcad398` and `glassloom-bd75b24f1af5aa2a`. Normal-motion trials pause the actual browser animations at native sample times. The error includes wrong destinations and the previous snap on activation, so it does not isolate the spring curve. Reduced motion skips the animation entirely. These tests cannot measure display cadence.

On the new build all 198 interrupted returns kept the action inert. Gripping the moving row and nudging another 20 px never dispatched the callback twice. A new full pull still works. The [independent pointer-history cases](../../../../site/scripts/test-contact-axis.mjs) finish each return before computing the next start coordinate. Measuring from a mid-return button previously put the next lift 152 px outside the row.

The contract covers held releases. Native callbacks arrived after lift, while the Web controller dispatches immediately at lift. Fast flicks with activation enabled, multi-action native rows, haptics, physical touch and assistive technology remain separate checks.

## Repeat

The first command uses saved evidence. To capture new measurements, use Xcode, XcodeGen and the 27.3 simulators. Set `PACKAGE_DIR` to an extracted Web package and choose a new output directory.

```sh
python3 scripts/check-swipe-motion --full --check-recorded
python3 scripts/check-swipe-motion --full "$PACKAGE_DIR" target/swipe-full
node site/scripts/test-swipe-full.mjs "$PACKAGE_DIR"/glassloom-*
```

Install the [browser dependencies](../../../../docs/agent-inspection.md#first-replay) before the last command. Append `--baseline` to record errors from a previous build.
