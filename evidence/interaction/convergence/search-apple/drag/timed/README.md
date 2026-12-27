# Touch delivery during iPad Search drags

**The lens kept moving while the contact stayed at Places.** Extending only the requested pause there from 100 to 200 ms moved the fastest drag’s rightmost center from x 462 to 471.5 pt in both repetitions. The lens narrowed from 116 to 107 pt at that extreme. All eight drags kept Explore visible during the sweep and ended on Saved, with the software keyboard closed.

The [earlier recordings](../README.md) used the planned touch duration to infer the start of a drag. On these eight new takes that method puts the start **14.7–59.0 ms late** relative to the app’s first touch receipt on the estimated movie clock. The new replays retain the actual positions and intervals between notifications. Keep the two sets of recordings separate. The extra clock and event observer can affect timing.

## Pause at Places

The [test](../../../../../../reference/search-tabs/SearchDragTests.swift) holds Listen for 300 ms, sweeps to Places, pauses, reverses to Saved, waits and lifts. The slower path requests 320 ms outward, 160 ms on return and 200 ms at Saved. The faster path requests 160, 80 and 100 ms respectively. Each row gives two observations of the same path and pause. The rightmost position is the largest measured center between receipt at Places and receipt of lift. Width comes from that same frame.

| Sweep | Requested pause | Rightmost center (pt) | Width there (pt) | Recorded frames |
| --- | ---: | ---: | ---: | --- |
| Slower | 100 ms | 469, 469 | 112, 110 | [First](dwell-one/comparison.png) · [Repeat](dwell-two/comparison.png) |
| Slower | 200 ms | 474.5, 474 | 101, 102 | [First](one/comparison.png) · [Repeat](two/comparison.png) |
| Faster | 100 ms | 462, 462 | 116, 116 | [First](one/comparison.png) · [Repeat](two/comparison.png) |
| Faster | 200 ms | 471.5, 471.5 | 107, 107 | [First](dwell-one/comparison.png) · [Repeat](dwell-two/comparison.png) |

The received contact reached x 465.5 pt on every sweep. The gap between the notification there and the first move back measured 116.6–116.7 ms for the short pause and 216.6–216.7 ms for the long pause. This includes travel to the next reported position. Notification counts varied, including 32 versus 28 for the slower original path. Use the delivered samples when replaying the drag. Filling each gap with uniform motion changes how soon the control sees the reversal.

## App and movie clocks

These are synthetic continuous touches on four disposable iPad A16 simulators, iPadOS 27.3, portrait, light appearance, 820 × 1180 pt at 2×. The host ran macOS 27.3.1 and Xcode 27.3 (27C47). Each simulator ran the slower and faster paths in fresh processes. The [capture script](../../../../../../scripts/capture-search-tabs) adds a [passive window recognizer](../../../../../../reference/search-tabs/DragClock.swift) and off-bar clock to a disposable copy of the SwiftUI fixture. The UI test alone uses Xcode’s private continuous event path API. Neither the observer nor the event bridge ships with Glassloom.

The table uses milliseconds. “Late by” subtracts the requested duration from the estimated time of the last detached Search button frame. “Residual” gives the 90th percentile and maximum absolute differences between aligned movie times and display-link targets.

| Recording | Speed | Planned | UITouch span | App receipt span | First changed rail | Late by | Residual p90 / peak |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [One](one/replay.json) | Slower | 1180 | 1216.7 | 1225.7 | 11.7 | 45.0 | 5.3 / 16.7 |
| [One](one/replay.json) | Faster | 740 | 750.0 | 758.1 | 11.0 | 29.3 | 6.7 / 19.0 |
| [Two](two/replay.json) | Slower | 1180 | 1216.7 | 1221.0 | 12.3 | 39.0 | 5.8 / 17.3 |
| [Two](two/replay.json) | Faster | 740 | 750.0 | 755.4 | 14.7 | 14.7 | 5.6 / 18.0 |
| [Dwell one](dwell-one/replay.json) | Slower | 1080 | 1116.7 | 1123.4 | 12.7 | 57.7 | 5.3 / 21.3 |
| [Dwell one](dwell-one/replay.json) | Faster | 840 | 850.0 | 862.1 | 11.7 | 36.7 | 4.4 / 25.7 |
| [Dwell two](dwell-two/replay.json) | Slower | 1080 | 1116.7 | 1125.1 | 12.3 | 59.0 | 4.7 / 21.7 |
| [Dwell two](dwell-two/replay.json) | Faster | 840 | 849.9 | 863.5 | 12.3 | 40.7 | 6.5 / 24.3 |

The [clock strip](one/timing.png) stores three rows per frame, each with 12 bits, least significant first. The rows encode callback time, display-link target time and cumulative receipt count. Times use whole milliseconds from first receipt. Target 4095 marks the initial touch before the first callback. The strip starts with the plain background. Each pixel is the mean luminance of the inner half of a cell along both axes.

The [verifier](../../../../../../scripts/check-search-drag-clock.py) pairs the first frame showing each distinct display-link target with that target. Across the 753 pairs it fits one offset per gesture using the median difference, keeping the original movie spacing at 600 ticks per second. This alignment uses neither the lens trajectory nor the commanded lift time. Repeated stamps can accompany different lens poses. The first frame after the estimated start in every take exceeded the [rail change threshold](../README.md#aligning-a-replay). Clock residuals describe the fit. Systematic display delays, exact presentation times and physical input latency remain unknown.

## Replay and verify

Each [receipt](one/receipts.json) holds callback time in seconds, window x and y in points, UITouch timestamp in seconds and phase (0 began, 1 moved, 3 ended). Each replay has two takes. The first and last rows of `contacts` are down and lift. The intervening rows are delivered moves. Columns are elapsed app receipt ms, x, y and elapsed UITouch ms. Both time series begin at zero independently. Each row of `frames` holds the original movie frame number, estimated ms from first receipt, center x and width in points. The native [strips](one/controls.png) include the preceding idle frame. Across 191 notifications, 1,142 of 1,286 frames after down had both edges resolved. Nulls preserve the 144 unmeasured poses.

From the repository root with Python 3.10+, NumPy and Pillow, regrade all four recordings and run the failure checks.

```sh
python3 scripts/check-search-drag-clock.py
python3 -m unittest scripts.test_search_drag_clock
```

For fresh captures, follow the [Xcode and simulator prerequisites](../../README.md#reproduce) and use new directories. Repeat both capture and extraction pairs with new paths for independent trials.

```sh
scripts/capture-search-tabs iPad-A16 target/timed-input drag-timed
python3 scripts/check-search-drag-clock.py --capture target/timed-input --directory target/timed-data
scripts/capture-search-tabs iPad-A16 target/dwell-input drag-dwell
python3 scripts/check-search-drag-clock.py --capture target/dwell-input --directory target/dwell-data --dwell
```
