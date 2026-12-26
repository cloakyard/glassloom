# When a SwiftUI stepper repeats

Run `scripts/compare-touch --stepper iPhone` and repeat with `iPad`. The iPhone 17 and iPad A16 simulators used build 24C64 of iOS and iPadOS 27.3. Each run has two appearances. XCTest supplied the contacts. The SwiftUI binding setter recorded every change relative to the original contact, including changes during a hold with no further moves. The [phone](iPhone.json) and [tablet](iPad.json) summaries use milliseconds and points.

| Contact within each appearance | Observed sequence |
| --- | --- |
| 1 and 2 | A tap and a 367 ms hold each changed the binding once on lift. |
| 3 and 7 | A 5.25 s hold made 43 changes in each direction. |
| 4 and 8 | Crossing before the first repeat made three changes on the opposite half. |
| 5 and 9 | Crossing after two repeats made five more changes in the reverse direction. |
| 6 and 10 | Dragging 125 pt upward after two repeats stopped the changes. |

Across the eight stationary long holds, the median interval was 502.01 ms for steps 1–5, 101.76 ms for 6–20 and 51.97 ms thereafter. The durations include simulator scheduling. The first interval starts at contact.

## Web replay

[Web steppers](../../../../ports/web/stepper.mjs) opt in with `touchRepeat: true`. The three intervals are rounded to whole milliseconds. The repeat count stays with the contact when crossing halves. Timers follow elapsed deadlines and skip missed ticks during a stall. Short taps still change once. The existing release-only default, mouse repeat options and pen behavior stay available.

The [consumer test](../../../../site/scripts/test-contact-consumer.mjs) advances a controlled clock through all three speeds. It covers a reversal, leaving the group, blocked delivery, reset, host edits, limit changes, same-task disable and re-enable, unmount and cancellation. In a separate real-time 5.25 s touch hold using a synthetic pointer with browser timers, Chromium 161, Firefox 162 and WebKit 27.2 each sent 43 changes. The last change occurred at 5,245, 5,254 and 5,244 ms respectively. These observations inform calibration. Actual finger input, scroll handoff, pen input and repeating while a screen reader is active remain open.

## Rust replay

Use `.touch_repeat(true)` on [GlassStepper](../../../../crates/glassloom/src/stepper.rs) before setting an optional enlarged target. A short tap commits once. A hold or a vertical drag across the seam can take ownership. Crossing between arrows preserves the repeat count. Leaving the target or losing ownership stops further changes. Mouse repeat keeps its existing cadence.

The deterministic clock test reached 43 changes at 5.25 s with two reversals. A separate [AppKit recording](../../touch/macos/stepper.json) exercised the ranges example on macOS 27.3.1. It covers 34 snapshots and 10 callbacks, including a limit, reversal, release, cancellation, leaving the face, a second contact and a value set through accessibility. Each snapshot checks all three accessible values. A repeat near a sampling boundary must land on exactly one of the two adjacent snapshots. The injected AppKit contacts do not establish hardware timing.

```sh
cargo test --locked -p glassloom --lib stepper::
scripts/compare-touch-appkit --stepper
scripts/compare-touch-appkit --stepper --check-recorded
```
