# SwiftUI slider behavior after lift

[Slider traces](traces.json) · December 27, 2026 · Xcode 27.3 (27C47) · iPhone 17 on iOS 27.3 and iPad A16 on iPadOS 27.3 (24C64). Both simulators used portrait orientation, Light and Dark appearances, and standard motion, transparency and contrast.

[Gestures 9–12](../../../../reference/interaction/TouchTests.swift) start with a half-second hold on the current thumb, move 66 pt right or left and lift immediately. XCTest requests 120 pt/s for the first pair and 320 pt/s for the next. The [SwiftUI slider](../../../../reference/interaction/Controls.swift) starts at 0.25 on a 252 pt rail. Each new grip uses the current accessibility percentage.

All four tests passed. The 16 strokes yielded 374 delivered events and 26 additional positions without independent readings. Every stroke still reported editing at lift and at the first probe past 100 ms. The eight slower strokes moved briefly in the direction of travel, then returned exactly to their lift values. The eight quicker strokes continued in that direction.

| Requested speed | Change from lift at 105–117 ms | Change from lift at 600–619 ms | First inactive reading |
| --- | ---: | ---: | ---: |
| 120 pt/s | 0.54–0.77 percentage points | 0 | 347–394 ms |
| 320 pt/s | 4.75–5.56 percentage points | 7.07–8.01 percentage points | 418–441 ms |

## Replaying a stroke

- Read `contacts` in order. The first row is down, the last is lift and the others are moves. Positions are window points. Each fraction and editing flag is the binding state after UIKit dispatch.
- `timestampMs` is touch time and `deliveredMs` is the [fixture’s observation time](../../../../reference/interaction/TouchApp.swift). Both start at the down event’s touch timestamp. In all eight quicker strokes, the final move and lift shared a touch timestamp. Keep both. `omittedPositions` counts coalesced points without an independent dispatch reading.
- `after100` and `after600` contain the first probes at least 100 and 600 ms after handling lift. Use their recorded elapsed milliseconds when sampling a model. `editingEndWindowMs` brackets the last active and first inactive readings on that same clock.

The simulators ran concurrently on one Mac. These binding samples cannot establish display cadence, rendered thumb position, hardware latency or cancellation behavior.

## Rust release comparison

The [replay](../../../../scripts/compare-slider-momentum.py) compiles the [production tracker](../../../../crates/glassloom/src/slider_control/momentum.rs) and spring with `rustc`. It anchors the 252 pt rail at the recorded lift position and binding, then maps earlier positions by their distance from lift. Each delivered move contributes once. This isolates release from any difference in thumb pickup. The baseline keeps the same binding fixed at lift.

Mean absolute binding error in rail points across both appearances and devices was as follows.

| Requested speed | Strokes | Fixed at lift, ≥100 ms | Rust, ≥100 ms | Fixed at lift, ≥600 ms | Rust, ≥600 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 120 pt/s | 8 | 1.739 | 0.102 | 0 | 0 |
| 320 pt/s | 8 | 12.914 | 1.368 | 19.656 | 1.000 |
| Both | 16 | 7.327 | 0.735 | 9.828 | 0.500 |

The largest errors were 2.0705 pt and 1.000004 pt respectively. On every quicker stroke the final 1 pt move shared lift’s timestamp. Rust counts that point as already applied and subtracts it from the projection. [Earlier SwiftUI recordings](../../../interaction/apple-27/sliders/README.md#when-the-binding-changes) show that last movement appearing after lift. Keeping the measured lift binding as the common starting value leaves the Rust landing 1 pt short.

Both editing probes matched on all 16 strokes. Rust closes the edit at 450 ms, 56–103 ms after the first inactive reading for slower strokes and 9–32 ms after it for quicker strokes. The exact SwiftUI end lies between probes. The tracker retains velocity through a stationary hold after movement. This study holds only before movement. The [separate held returns](../../../interaction/apple-27/slider-returns-0.3/README.md) include a 450 ms target hold but lack these timed binding probes.

From the repository root, run the regression check with Python and Rust installed.

```sh
python3 scripts/compare-slider-momentum.py --check evidence/macos/inspection/momentum/traces.json
```

The check requires both directions and speeds on each simulator in each appearance, editing at the first probe and idle at the second. Mean and maximum errors must stay within 0.8 and 2.1 pt at the first probe, then 0.6 and 1.01 pt at the second. These limits guard this recording. Omit `--check` to inspect a different capture. The JSON includes normalized fractions, errors in points and a breakdown by device and speed.

## Repeat

Use the [simulator setup](../../../../docs/integration.md#compare-tab-motion-on-mac) with OS 27.3. Run the [study](../../../../scripts/compare-touch) from the repository root and pass the two reported directories to the [exporter](../../../../scripts/summary-slider-momentum.py).

```sh
mkdir -p target
scripts/compare-touch --study iPhone > target/momentum-phone.log & phone_pid=$!
scripts/compare-touch --study iPad > target/momentum-tablet.log & tablet_pid=$!
wait "$phone_pid" && wait "$tablet_pid"
phone=$(sed -n 's/^Exploratory SwiftUI captures: //p' target/momentum-phone.log)
tablet=$(sed -n 's/^Exploratory SwiftUI captures: //p' target/momentum-tablet.log)
python3 scripts/summary-slider-momentum.py "$phone" "$tablet" > target/momentum.json
```
