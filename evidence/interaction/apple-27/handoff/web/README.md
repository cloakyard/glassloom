# Web stepper in a scrolling panel

The [Chromium replay](../../../../../site/scripts/replay-stepper-input.mjs) mounts the packaged stepper with `touchRepeat: true` inside an open shadow root. The scrollable panel sits outside the root. Chromium's DevTools protocol supplies touch input to the browser. The fixture records trusted pointer events, native scrolling, and changes to the numeric field on the live browser clock.

The run used `glassloom-5e6f4bd6f60890d1` at `367ecfb5` on macOS 27.3.1 in headless Chromium 161.0.8219.4 with an 820 × 720 mobile viewport.

| Trial | Observed result |
| --- | --- |
| Fast upward swipe | The first move covered 12 px at 75 ms. The viewport panned 100 px. No edits. |
| Slow upward swipe | Movement reached 3 px at 99 ms and 12 px at 215 ms. No pan or edit. |
| Late exit and return | Leaving at 236 ms and returning before the 903 ms lift caused no pan or edit. |
| Short hold | Lifting at 593 ms produced one change. |
| Longer hold | One repeat arrived at 654 ms. Lifting at 741 ms produced no further change. |
| Crossing | Crossing to minus at 246 ms produced two decrements. |
| Reversal | After two increments, crossing at 1,366 ms reversed the next four edits. The first decrement came 296 ms after crossing. The last interval was 103 ms. |
| Cancellation | Cancelling after a 32 px exit left no edit or active press. |
| Second finger | Chromium cancelled the pointer. The stepper left the two-finger move unblocked. |

The [SwiftUI observations](../README.md) informed the 150 ms grace period. This test uses independent input paths and requested delays. It measures browser behavior on this host. It cannot establish the exact native threshold, hardware timing, or Firefox, WebKit and mobile Safari scroll arbitration.

## Reading the recording

The [recorded samples](chromium.json) use milliseconds from the first pointer down. Each move contains the delivery time and horizontal and vertical displacement in CSS pixels. Each change contains the delivery time and new value. `scroll` is the final vertical offset and `peak` the largest observed scroll event offset. `stopped` means a listener prevented at least one touch move. `multi` means a touch move carried multiple contacts. The second-contact case checks that the stepper yielded the gesture. It does not measure resulting zoom.

## Reproduction

With the site's dependencies and Playwright Chromium installed, run these commands from the repository root.

```sh
node site/scripts/replay-stepper-input.mjs
node site/scripts/replay-stepper-input.mjs --check-recorded
```

The first command builds a temporary package and prints a fresh JSON record. The second grades the saved recording without launching a browser.
