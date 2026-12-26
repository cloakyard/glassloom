# SwiftUI glass and gestures on Apple 27

Recorded on Apple silicon with macOS 27.3.1 (26C91), Xcode 27.3 (27C47) and Swift 6.4.4. XCTest supplied touch and typing on disposable iPhone 17 (402 × 874 pt, 3×) and iPad A16 (820 × 1180 pt, 2×) simulators running iOS and iPadOS 27.3 (24C64). The fixtures reported a maximum of 60 Hz. These studies leave physical touch, 120 Hz presentation and assistive technology open.

## Catalog and input

The [native catalog](../../../reference/catalog/README.md) passed **136/136 XCTest executions** across 99 component names. Each device ran 34 cases in light and dark appearances with Reduce Motion off. A case can exercise several components. The separate [slider study](sliders/README.md) brings the two suites to **100 distinct scripted targets**. Of the 134 entries, 34 still have no direct script. These include materials and layout primitives that need checks in a host. Passing a SwiftUI case establishes only the assertions in that case. Port behavior and visual fidelity require separate comparisons.

The [inventory](../../../scripts/audit_interactions.py) groups the entries into nine review areas. For still images, 103 entries map to reference pages, 18 are configured without showing their active state and 13 need a different host or scene. A scripted test can use a different page from the still.

| Device | 25 light pages | 25 dark pages | XCTest results | Standard and reduced motion |
| --- | --- | --- | --- | --- |
| iPhone | [Light](iPhone-light.jpg) | [Dark](iPhone-dark.jpg) | [68/68 passed](catalog/iPhone.json) | [Controls](iPhone-comparison.png) · [Switch](iPhone-switch.png) · [Clock](iPhone-motion.json) |
| iPad | [Light](iPad-light.jpg) | [Dark](iPad-dark.jpg) | [68/68 passed](catalog/iPad.json) | [Controls](iPad-comparison.png) · [Switch](iPad-switch.png) · [Clock](iPad-motion.json) |

The earlier six-case runs on [iPhone](iPhone-tests.json) and [iPad](iPad-tests.json) are excluded from the totals above. The initial iPhone switch test tapped the center of its labeled row. Tapping the child track changed both the accessibility value and SwiftUI binding on the repeat. The first document browser launch also produced blank frames. The catalog now checks for content below the title. The final phone run captured all 50 pages. A nonblank page can still hide adaptive controls.

The expanded runs include 180 screenshots from 29 cases, with four matching sets of 45 states. They use the corrected midpoint for joined glass. At one spatial frequency, 12 pt black and white stripes, the five material thicknesses reduced measured contrast to 0–1 channel levels. Default glass retained more contrast, 31–32 in light and 47–49 in dark appearance. This reading alone cannot establish the blur radius. See the [catalog methods](../../../reference/catalog/README.md#read-the-273-results) and [indicator measurements](catalog/indicators-all.json).

Check each case against its test plan, OS, page and appearance from the project root.

```sh
python3 scripts/audit_interactions.py \
  --interactions evidence/interaction/apple-27/catalog/iPhone.json \
  --interactions evidence/interaction/apple-27/catalog/iPad.json
```

### Touch fixture

The [56 recordings](contacts.json) count each device and condition separately. The latest eight add 116 tab contacts and 72 independent button holds to the previous 856. The slider study reuses contacts in the controls recordings.

| Fixture | Recordings | Contacts | Moved | Initially still ≥400 ms |
| --- | ---: | ---: | ---: | ---: |
| Controls, including standard and reduced motion | 8 | 88 | 76 | 80 |
| Menu | 4 | 72 | 28 | 20 |
| Presentations | 4 | 40 | 4 | 4 |
| Tabs, four rounds | 16 | 464 | 320 | 400 |
| Slider optics | 4 | 28 | 16 | 24 |
| Button drags | 4 | 96 | 96 | 96 |
| Single, double and triple button taps | 8 | 144 | 0 | 0 |
| Independent button holds | 4 | 72 | 0 | 12 |
| Stepper | 4 | 40 | 24 | 24 |
| **Total** | **56** | **1,044** | **564** | **660** |

Quiet time runs from contact to first recorded displacement or lift. A hold followed by a drag can count in both columns. No contact ended in a system cancel. A button declining to activate after an outside lift is a different event. Menu commands can receive events in other windows, so the counts describe the host window only. Catalog input and AppKit simulation are separate.

In the JSON, `bindingChanges` counts contacts with a changed reading in each sampled phase. A change first visible at lift may have happened during a hold. The [stepper trace](stepper/README.md) records every setter call for that reason.

## Shared motion

The [spring comparison](../../../scripts/check-springs) checked 2,480 samples each against SwiftUI on the iPhone and iPad simulators and macOS, including high bounce, initial velocity and a nonzero impulse at the target. The Rust maximum error stayed below 0.00000034 pt and 0.0000102 pt/s. Web stayed below 2.14 × 10⁻¹⁴ pt and 4.55 × 10⁻¹³ pt/s.

- Carry visible height and speed through a second grip. The [desktop lift](../../../crates/glassloom/src/spring.rs) rescales time when the incoming speed exceeds the monotone cubic limit. The switch, slider and toolbar use this helper.
- The [Web lift](../../../ports/web/spring.mjs) retains the analytical state through long holds and missed display frames. A solid cap can compress through rest. A released magnifier stops at its first crossing.
- Keep contact ownership and callbacks separate from the painted glass. On both 27.3 simulators the glass button grew from 118 to 134 pt on press. After a short drag the action count was one. A second drag 100 pt right and 45 pt up invoked the action on iPhone only. The picker and slider continued working on both devices.
- Under Reduce Motion the button stayed 118 pt wide. Slider and switch thumbs stayed white during drag. The reduced button, picker and slider samples labeled “held” and “dragged” coincide with first movement and lift respectively. The switches have distinct stationary samples. See the [phone measurements](iPhone-results.json), [tablet measurements](iPad-results.json) and the switch readings for [iPhone](iPhone-switch.json) and [iPad](iPad-switch.json).

## Held glass

The [touch shader](../../../shaders/glass.wgsl) uses one reflection model for raised switches, segmented pickers and sliders. Both horizontal edges catch light. The curved ends darken and the lower edge carries a broader reflection. A slider also folds a narrow strip of its local rail into the top edge. Removing that sample entirely lost the reversed fill in a separate two-color Web overlay test. Keeping it increased the pooled rim error from 10.408 to 10.469 levels and restored the local color on WebGPU and WebGL 2. Tab magnification retains its own optical path.

| Simulator | Measured frames | Mean spacing error | Previous rim MAE | Revised rim MAE |
| --- | ---: | ---: | ---: | ---: |
| iPhone | 18 | 0.103 pt | 23.838 | 10.510 |
| iPad | 17 | 0.099 pt | 24.123 | 10.426 |
| Both | 35 | 0.101 pt | 23.976 | 10.469 |

A Metal WebGPU adapter rendered every frame from a matching stripe chart. Each rim score measures absolute RGB error in the inner 2 pt, on a scale of 0–255. Each of the 35 frames improved. The flat face at least 5 pt inside remained byte-identical and stripe spacing changed by at most 0.001 pt. Estimates from the iPhone informed the fit. Tablet baselines informed registration checks and both sets informed the final rail regression check. These are calibration results. The simulated chart omits labels and shadows. Moving light, different artwork and other renderers remain open.

The [archive](held) contains original held crops, conditions and timing excerpts. One phone slider had a discontinuous movie clock. Four more slider crops had stripes too close to the bevel. The green switch-off rail obscures the chart. Button crops are outside this metric. Run from the project root with the [measurement dependencies](../../../docs/integration.md#compare-tab-motion-on-mac).

```sh
npm ci --prefix scripts/webgpu --ignore-scripts
npm test --prefix scripts/webgpu
git show 687fa33c:shaders/glass.wgsl > target/before-touch.wgsl
python3 scripts/webgpu/compare.py evidence/interaction/apple-27/held --check-rim-against target/before-touch.wgsl
```

## Pressing and dragging tabs

The first two rounds compared the [Web dock](../../../ports/web/editor-dock.mjs) against the baseline at `687fa33c`. The [rim reader](../../../scripts/measure-tab-press.py) estimates center and width from the curved edges in marked SwiftUI frames. It pairs identical fixture timestamps for the four held switches in both appearances. Each JSON file records both Web builds and all omissions. Width and center are in points.

| Device and recording | Usable stamps | Width MAE before | Width MAE after | Center MAE after |
| --- | ---: | ---: | ---: | ---: |
| [iPhone calibration](iPhone-calibration.json) | 181/184 | 7.88 | 1.73 | 4.76 |
| [iPad calibration](iPad-calibration.json) | 183/186 | 5.95 | 2.51 | 3.58 |
| [iPhone repeat](iPhone-held.json) | 189/191 | 8.97 | 2.29 | 4.28 |
| [iPad repeat](iPad-held.json) | 179/180 | 6.65 | 3.06 | 6.22 |

The first repeat used fixed press parameters. Mean center error changed by less than 0.01 pt on each device. On long iPad switches it averaged 22.02 pt in the first 100 ms. The [viewer](../../../docs/integration.md#compare-tab-motion-on-mac) also shows motion after lift.

The [third round](tabs/README.md) used fresh recordings to check two subsequent changes. Allowing the contracting side to shift the center reduced mean absolute press error from 5.08 to 3.68 pt on iPhone and 5.95 to 3.79 pt on iPad. The signed iPhone bias grew from +2.29 to +3.08 pt. Early center error on long jumps still averaged 13.08 and 20.79 pt respectively. Allowing stretch in both directions and more lag during fast drags reduced mean absolute width error from 4.81 to 1.93 pt on iPhone and 6.05 to 3.20 pt on iPad. Web still led SwiftUI on the fastest forward sweep. The drag comparison matched 1,139 of 1,363 moves to usable frames.

In a [fourth round](tabs/continuation/README.md), the Web rim lag varied with speed and distance. On 38 matched stamps in the first 100 ms of two-slot switches, mean center error fell from 12.896 to 8.394 pt. Across 352 of 360 press stamps the mean fell from 3.616 to 2.993 pt. Two earlier recordings got worse on long switches. The four native suites passed. Both wrappers stopped after capture when the running script changed. We rechecked all four movies and 116 contact logs offline.

In each repeat round, WebKit 27.2, Chromium 161 and Firefox 162 matched all 116 selections and 92 change callbacks. Changes appeared at lift. The final iPad wrapper stopped after both native suites passed. Both movies and 58 logs were recovered for offline replay.

## Other controls and remaining differences

Menu selection, visibility and callback counts matched seven scenarios per appearance and device in all three engines. Native XCTest also exercised stepper, sheet pull, alert dismissal and full-screen presentation. The six drags per motion setting use a separate uniform backdrop.

**[Glass buttons](buttons/README.md).** Across three sizes, all 48 phone drags and 18 of 48 tablet drags fired once. The face stayed enlarged even when SwiftUI declined the action. Two drags exceeded the 100 ms alignment limit. On the other 94, press width error fell from 1.508 to 1.110 pt with continuous loading. Release error stayed at 1.279 pt. SwiftUI fired once for each of 144 short taps and 72 independent holds.

The Web model agreed about growth above 1 pt in 64/72 rapid sequences and 70/72 independent holds. Mean width error on the holds fell from 1.944 to 1.577 pt. The 95th percentile rose from 6.394 to 6.844 pt. Release after the requested 155 ms hold needs another check. Across all 4,452 recorded timestamps Rust and Web predicted the same width gain within 0.000001 pt. This compares the shared motion. The painted label, actual frame delivery, browser activation and drag cutoff still need review.

**[Progress and capacity](../indicators/compact/README.md).** Both simulator layouts showed a 4 pt track with the same proportional fill. Mac and Web now share the track treatment across both indicators. Their settled fills matched the reference spans at 25% and 75%. Check moving fills separately.

**[Sliders](sliders/README.md).** With [delivered pickup and momentum](../../../ports/web/README.md#let-a-slider-coast-after-lift), 16/16 landings came within 0.5 pt across the three browsers. One tablet recording informed the pickup change when two moves arrived together. An independent repeat is still needed. The fast strokes still differ by about 1 pt at lift. In the default precise mode the [control replay](../../../site/scripts/replay-control-input.mjs) still fails all eight fast landings in each browser. Precise seeking stops at lift. SwiftUI coasted as much as 21.57 pt farther on iPhone and 19.24 pt on iPad.

**[Steppers](stepper/README.md).** Eight stationary 5.25 s holds made 43 changes each. Median intervals fell from 502.01 ms for steps 1–5 to 101.76 ms for 6–20 and 51.97 ms thereafter. Crossing halves reversed direction and leaving the group stopped the repeats. The opt-in Web `touchRepeat` mode reproduced 43 changes per synthetic 5.25 s hold in each engine. Rust uses the same intervals with `.touch_repeat(true)`. Its deterministic test reached 43 changes. The separate AppKit stepper replay passed 34 frames and 10 callbacks. Physical touch and scroll handoff remain open.

The separate [Mac Settings replay](settings/README.md) checked 13 states and eight window-return checkpoints per configuration. The GPUI slider takes focus during a pointer drag while SwiftUI leaves it in the profile field.

On Mac the simulated AppKit sequence covered 466 states and 118 callbacks across eight examples. The opening menu previously clipped five of 76 accessibility row heights below 44 pt. Reading the viewport before the animated paint mask kept all 76 at 44 pt. The packaged slider passed increment, decrement, rounding and clamping. Both library window returns and nine toolbar phases passed. Separate Metal pointer captures gave mean slider width errors of 0.529 pt in light and 0.438 pt in dark appearance. These checks do not establish physical touch equivalence or platform-wide verification.

## Mac switch travel

The [first](mac-switch-first.json) and [reverse-order](mac-switch-reverse.json) complete runs include 48 crossings and 12 reversals. Center and span errors averaged 0.736 and 0.334 pt. The crossing time difference averaged 10.53 ms and reached 26.39 ms. Mean center errors at 90, 150 and 230 ms reversal delays were 0.581, 0.658 and 0.541 pt respectively. Comparing the held face and the darkest rim positions separately keeps a timing miss visible.

Some earlier concurrent captures missed required frames, including an entire press in a 691 ms gap, or failed to reach the target during reversal. The results above are from repeats with fewer concurrent jobs. The ordinary check then passed 36 phases per appearance. These repeats cannot establish behavior under load.
