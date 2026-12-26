# SwiftUI glass and gestures on Apple 27

Recorded on Apple silicon with macOS 27.3.1 (26C91), Xcode 27.3 (27C47) and Swift 6.4.4. XCTest supplied touch and typing on disposable iPhone 17 (402 × 874 pt, 3×) and iPad A16 (820 × 1180 pt, 2×) simulators, build 24C64. The fixtures reported a maximum of 60 Hz. These studies leave physical touch, 120 Hz presentation and assistive technology open.

## Catalog and input

[Reproduce the native catalog](../../../reference/catalog/README.md) and [audit the inventory](../../../scripts/audit_interactions.py). The 134 entries have nine review areas. Of these entries, 103 map to reference pages, 18 are configured without showing their active state and 13 need a different host or scene. The two suites direct gestures at 19 distinct entries. Some of the remaining entries are materials, layout primitives and commands with no independent touch action.

| Device | 25 light pages | 25 dark pages | XCTest results | Standard and reduced motion |
| --- | --- | --- | --- | --- |
| iPhone | [Light](iPhone-light.jpg) | [Dark](iPhone-dark.jpg) | [Six cases and switch retry](iPhone-tests.json) | [Controls](iPhone-comparison.png) · [Switch](iPhone-switch.png) · [Clock](iPhone-motion.json) |
| iPad | [Light](iPad-light.jpg) | [Dark](iPad-dark.jpg) | [Six cases](iPad-tests.json) | [Controls](iPad-comparison.png) · [Switch](iPad-switch.png) · [Clock](iPad-motion.json) |

Both appearances passed the glass button, editing, navigation, row action, search and value tests on both devices. The initial iPhone switch test tapped the center of its labeled row. Tapping the child track changed both the accessibility value and SwiftUI binding on the repeat. The first document browser launch also produced blank frames. The catalog now checks for content below the title. The final phone run captured all 50 pages. A nonblank page can still hide adaptive controls.

The [28 recordings](contacts.json) from the separate touch fixture contain 460 logged contacts. Of these, 284 moved and 328 stayed still for at least 400 ms before displacement or lift. The groups overlap. No contact ended in a system cancel. A button declining to activate after an outside lift is a different event. Menu commands can receive events in other windows, so the raw counts describe the host window only. Catalog typing and AppKit simulation are separate.

## Shared motion

The [spring comparison](../../../scripts/check-springs) checked 2,480 samples per platform against SwiftUI, including high bounce, initial velocity and a nonzero impulse at the target. The Rust maximum error stayed below 0.00000034 pt and 0.0000102 pt/s. Web stayed below 2.14 × 10⁻¹⁴ pt and 4.55 × 10⁻¹³ pt/s.

- Carry visible height and speed through a second grip. The [desktop lift](../../../crates/glassloom/src/spring.rs) rescales time when the incoming speed exceeds the monotone cubic limit. The switch, slider and toolbar use this helper.
- The [Web lift](../../../ports/web/spring.mjs) retains the analytical state through long holds and missed display frames. A solid cap can compress through rest. A released magnifier stops at its first crossing.
- Keep contact ownership and callbacks separate from the painted glass. On both 27.3 simulators the glass button grew from 118 to 134 pt on press. After a short drag the action count was one. A second drag 100 pt right and 45 pt up invoked the action on iPhone and cancelled it on iPad. The picker and slider continued working on both devices.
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

## Pressing another tab

The [Web dock](../../../ports/web/editor-dock.mjs) uses the magnitude of travel for the initial press and signed velocity for a drag. The [rim reader](../../../scripts/measure-tab-press.py) estimates center and width from the curved edges in marked SwiftUI frames. It pairs identical fixture timestamps for the four held switches in both appearances. The baseline was `687fa33c`. Each JSON file records both Web builds and all omissions. Width and center are in points.

| Device and recording | Usable stamps | Width MAE before | Width MAE after | Center MAE after |
| --- | ---: | ---: | ---: | ---: |
| [iPhone calibration](iPhone-calibration.json) | 181/184 | 7.88 | 1.73 | 4.76 |
| [iPad calibration](iPad-calibration.json) | 183/186 | 5.95 | 2.51 | 3.58 |
| [iPhone repeat](iPhone-held.json) | 189/191 | 8.97 | 2.29 | 4.28 |
| [iPad repeat](iPad-held.json) | 179/180 | 6.65 | 3.06 | 6.22 |

Both repeats were recorded after fixing the press parameters. Mean center error changed by less than 0.01 pt on each device. On the long iPad switches, center error averaged 22.02 pt in the first 100 ms. Keep this difference open. The [viewer](../../../docs/integration.md#compare-tab-motion-on-mac) also shows motion after lift. WebKit 27.2, Chromium 161 and Firefox 162 reproduced selections and callback counts on all 116 repeat contacts. The 92 selection changes first appeared in the lift packet. This checks discrete state separately from optical alignment.

## Other controls and remaining differences

Menu selection, visibility and callback counts matched seven scenarios per appearance and device in all three engines. Native XCTest also exercised stepper, sheet pull, alert dismissal and full-screen presentation. The six drags per motion setting use a separate uniform backdrop.

For sliders, keep the precise default gate visible. The [control replay](../../../site/scripts/replay-control-input.mjs) failed it on all four fast strokes per device in all three browsers. The precise mode stops at lift. SwiftUI coasted as much as 21.57 pt farther on iPhone and 19.24 pt on iPad. With [delivered momentum](../../../ports/web/README.md#let-a-slider-coast-after-lift), 8/8 phone and 7/8 tablet landings came within 0.5 pt. The remaining 6 pt discrepancy started at tablet pickup when two moves were delivered together. Recheck the crossing before changing the shared pickup rule.

On Mac the simulated AppKit sequence covered 466 states and 118 callbacks across eight examples. The opening menu previously clipped five of 76 accessibility row heights below 44 pt. Reading the viewport before the animated paint mask kept all 76 at 44 pt. The packaged slider passed increment, decrement, rounding and clamping. Both library window returns and nine toolbar phases passed. Separate Metal pointer captures gave mean slider width errors of 0.529 pt in light and 0.438 pt in dark appearance. These checks do not establish physical touch equivalence or platform-wide verification.

## Mac switch travel

The [first](mac-switch-first.json) and [reverse-order](mac-switch-reverse.json) complete runs include 48 crossings and 12 reversals. Center and span errors averaged 0.736 and 0.334 pt. The crossing time difference averaged 10.53 ms and reached 26.39 ms. Mean center errors at 90, 150 and 230 ms reversal delays were 0.581, 0.658 and 0.541 pt respectively. Comparing the held face and the darkest rim positions separately keeps a timing miss visible.

Some earlier concurrent captures missed required frames, including an entire press in a 691 ms gap, or failed to reach the target during reversal. The results above are from repeats with fewer concurrent jobs. The ordinary check then passed 36 phases per appearance. These repeats cannot establish behavior under load.
