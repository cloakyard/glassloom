# Cancelling before the next GPUI paint

The Mac probe sent simulated direct contacts to the live AppKit view of
the [Soundings example](../../../../../crates/glassloom/examples/button.rs)
on macOS 27.3.1. In both appearances the earlier build started **zero of
three** cancelled returns before the next finger arrived. The revised build
started **all three** in each appearance. Both builds activated exactly seven
times per run. Neither activated on cancellation.

The [probe patch](trace.patch) prints the plate’s state on an incoming grip,
the first call that begins a return and the action count. The traces list
AppKit and accessibility events first, then the Rust log. A `released=true`
line means the previous lift had begun returning. The first three re-grips
follow a cancellation. Two more belong to ordinary triple taps.

| Revision and appearance | Measured gaps in ms | Extra width at re-grip in pt |
| --- | --- | --- |
| [9188f74a light](earlier-Light.txt) | 1.732, 18.082, 35.104 | 11.99, 14.40, 15.74 |
| [a06ff668 light](current-Light.txt) | 1.395, 16.281, 35.132 | 11.50, 11.85, 7.95 |
| [9188f74a dark](earlier-Dark.txt) | 1.333, 17.008, 35.093 | 11.10, 14.33, 15.78 |
| [a06ff668 dark](current-Dark.txt) | 1.446, 18.076, 34.567 | 11.89, 11.87, 8.11 |

The gaps use the elapsed time from cancellation dispatch to the next AX
reading before the new down. Width is the recorded lift times 16 pt.
These are model values in a running app. The timing varies, and the
probe does not compare painted pixels with SwiftUI.

The three contacts each requested 149 ms before cancellation, then 1, 16
or 33 ms on the main thread before pressing the same button again. Both
events went through GPUIView in the same queue turn with no intervening
paint. The [new observer](../../../../../crates/glassloom/src/button/touch_lift.rs)
ends the press when GPUI notifies its owner of a lost preview. A resolved
tap removes the observer before that notification. The test also exercises
a second finger, a long cancelled hold and a final successful press.
It cannot establish hardware touch latency or recover earlier OS timestamps.

## Repeat

Run from the repository root. With no arguments the script checks the
archived traces. The second command needs a prepared checkout with the
two commits and a graphical Mac session. It builds and instruments temporary
copies, sends contacts through [DirectTouch](../../../../../reference/interaction/DirectTouch.m)
and removes the temporary Rust output on exit.

```sh
python3 evidence/interaction/touch/macos/button-returns/replay.py
python3 evidence/interaction/touch/macos/button-returns/replay.py --output target/button-returns
```
