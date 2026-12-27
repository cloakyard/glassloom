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
| 320 pt/s | 8 | 12.914 | 1.127 | 19.656 | 1.000 |
| Both | 16 | 7.327 | 0.614 | 9.828 | 0.500 |

The largest errors were 1.821734 pt and 1.000004 pt respectively. On every quicker stroke the final 1 pt move shared lift’s timestamp. Rust counts that point as already applied and subtracts it from the projection. [Earlier SwiftUI recordings](../../../interaction/apple-27/sliders/README.md#when-the-binding-changes) show that last movement appearing after lift. Keeping the measured lift binding as the common starting value leaves the Rust landing 1 pt short.

Both editing probes matched on all 16 strokes. Rust closes the edit at 450 ms, 56–103 ms after the first inactive reading for slower strokes and 9–32 ms after it for quicker strokes. The exact SwiftUI end lies between probes. The tracker retains velocity through a stationary hold after movement. This study holds only before movement. The [separate held returns](../../../interaction/apple-27/slider-returns-0.3/README.md) include a 450 ms target hold but lack these timed binding probes.

### Comparing the two spring responses

The [original archive](../../../interaction/apple-27/sliders/README.md) and [repeat](../../../interaction/apple-27/sliders/repeat/README.md) add 32 simulator strokes. With the 360 ms response at `4fd05abe4`, two early checks failed. The original dark iPad forward stroke at 320 pt/s missed by 2.280 pt at 109.742 ms, above the 2.1 pt maximum. The repeat averaged 0.821 pt, above the 0.8 pt limit.

Using the shared 350 ms spring response for projected releases reduced early error in all three sets. Each row covers 16 strokes. The table reports mean absolute error and maximum error in rail points at the first probe after 100 ms.

| Recording | 360 ms mean | 360 ms max | 350 ms mean | 350 ms max |
| --- | ---: | ---: | ---: | ---: |
| This study | 0.735 | 2.070 | 0.614 | 1.822 |
| Original archive | 0.706 | 2.280 | 0.610 | 2.016 |
| Repeat archive | 0.821 | 1.636 | 0.700 | 1.420 |

The 350 ms response passed the same limits on each recording. Slow returns, the 450 ms editing deadline and all 48 settled values were unchanged. Editing matched at all 96 probes. These three recordings informed calibration.

From the repository root, run the regression checks with Python and Rust installed.

```sh
python3 scripts/compare-slider-momentum.py --check evidence/macos/inspection/momentum/traces.json
python3 scripts/compare-slider-momentum.py --check evidence/interaction/apple-27/sliders
python3 scripts/compare-slider-momentum.py --check evidence/interaction/apple-27/sliders/repeat
```

The check requires both directions and speeds on each simulator in each appearance, editing at the first probe and idle at the second. Mean and maximum errors must stay within 0.8 and 2.1 pt at the first probe, then 0.6 and 1.01 pt at the second. Omit `--check` to inspect results outside these limits. The JSON includes normalized fractions, errors in points and a breakdown by device and speed.

The earlier archives retain gestures 8–13 and the simulator settings. The replay uses the same [stroke parser](../../../../scripts/summary-slider-momentum.py) for gestures 9–12 and checks slider binding continuity from the preceding picker hold to the next switch press. It cannot verify the original XCTest logs or the other gestures from this subset.

## Hidden Metal control

The [timeline replay](replays.json) runs the actual Rust slider in a hidden GPUI window on an M2 Max, macOS 27.3.1, 2× scale, Light appearance and standard motion, transparency and contrast. Synthetic contacts traverse the macOS recognizer. The host advances one batch of display callbacks before drawing a sample to a private Metal texture. Movement timestamps are independent of rendering time.

All 16 scenarios passed 924 checks across 110 frames, with 68 contact events and 46 value callbacks. The [fixture](../../../../reference/inspection/timeline.rs) starts at 50% on a 252 pt rail. Both fast and slow strokes move 33 pt, then 10 pt farther, then lift at that last timestamp. The last interval is 33 ms for quick movements and 165 ms for slower ones. This input isolates delivery and cancellation in the live control. The simulator strokes above have a different pickup and velocity history.

| Release | Travel just after 100 ms | Travel at rest |
| --- | ---: | ---: |
| Quick right | +12.54 pt | +20 pt |
| Quick left | −12.91 pt | −20 pt |
| Slow right | +1.46 pt | 0 pt |
| Slow left | −1.46 pt | 0 pt |

Distances start at lift. Compare the rightward [lift](images/fast-right-lift.png), [glide](images/fast-right-glide.png) and [resting thumb](images/fast-right-final.png). The edited value, callback history, lens center when present, and final cap regions are checked separately. The other scenarios cover default and stepped sliders, Reduce Motion, rail presses, return to start, cancellation, re-grip, key takeover, Escape, host correction, resize and deactivation. Interruptions arrive before the first glide frame. Re-gripping partway through a displayed glide still needs a separate test.

The [portable checker](../../../../scripts/check-inspect-captures.py) verifies the saved receipts, region assertions and PNG hashes. The [native inspector](../../../../docs/agent-inspection.md#inspect-a-slider-after-lift) needs a logged-in Mac with Metal. A hidden draw cannot establish presentation latency or a visual match to SwiftUI.

```sh
python3 scripts/check-inspect-captures.py
python3 scripts/inspect-macos.py suite native/timeline --capture frames
```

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
