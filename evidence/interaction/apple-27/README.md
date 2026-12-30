# SwiftUI glass and gestures on Apple 27

Recorded on Apple silicon with macOS 27.3.1 (26C91), Xcode 27.3 (27C47) and Swift 6.4.4. XCTest supplied touch and typing on disposable iPhone 17 (402 × 874 pt, 3×) and iPad A16 (820 × 1180 pt, 2×) simulators running iOS and iPadOS 27.3 (24C64). The fixtures reported a maximum of 60 Hz. These studies leave physical touch, 120 Hz presentation and assistive technology open.

## Catalog and input

The [native catalog](../../../reference/catalog/README.md#read-the-273-results) passed **204/204 XCTest executions** covering 122 of 134 component names. Each of 51 cases ran on both devices in both appearances with Reduce Motion off. The receipts combine five successful source sessions per device. These include the system toolbar command comparison and the document creation and editing test. The toolbar command opened the Customize panel on iPad. The iPhone menu omitted it.

The main shortcut tests send an unmodified arrow before the shortcuts because the simulator sometimes ignored the first key during calibration. The [separate first-key tests](../../../reference/catalog/README.md#first-key-after-a-pause) record the remaining uncertainty. Eleven APIs are unavailable on iOS. PasteButton still needs a test with verified pasteboard isolation. Port behavior and visual fidelity require separate comparisons.

The [inventory](../../../scripts/audit_interactions.py) groups the entries into nine review areas. For still images, 103 entries map to reference pages, 18 are configured without showing their active state and 13 need a different host or scene. A scripted test can use a different page from the still.

| Device | 25 light pages | 25 dark pages | XCTest results | Standard and reduced motion |
| --- | --- | --- | --- | --- |
| iPhone | [Light](iPhone-light.jpg) | [Dark](iPhone-dark.jpg) | [102/102 passed](catalog/iPhone.json) | [Controls](iPhone-comparison.png) · [Switch](iPhone-switch.png) · [Clock](iPhone-motion.json) |
| iPad | [Light](iPad-light.jpg) | [Dark](iPad-dark.jpg) | [102/102 passed](catalog/iPad.json) | [Controls](iPad-comparison.png) · [Switch](iPad-switch.png) · [Clock](iPad-motion.json) |

The earlier six-case runs on [iPhone](iPhone-tests.json) and [iPad](iPad-tests.json) are excluded from the totals above. The initial iPhone switch test tapped the center of its labeled row. Tapping the child track changed both the accessibility value and SwiftUI binding on the repeat. The first document browser launch also produced blank frames. The catalog now checks for content below the title. The final phone run captured all 50 pages. A nonblank page can still hide adaptive controls.

The expanded runs include 316 screenshots from 46 cases, with four matching sets of 79 states. They use the corrected midpoint for joined glass. At one spatial frequency, 12 pt black and white stripes, the five material thicknesses reduced measured contrast to 0–1 channel levels. Default glass retained more contrast, 31–32 in light and 47–49 in dark appearance. This reading alone cannot establish the blur radius. See the [catalog methods](../../../reference/catalog/README.md#read-the-273-results) and [indicator measurements](catalog/indicators-all.json).

Check each case against its test plan, OS, page and appearance from the project root.

```sh
python3 scripts/audit_interactions.py \
  --interactions evidence/interaction/apple-27/catalog/iPhone.json \
  --interactions evidence/interaction/apple-27/catalog/iPad.json
```

### Touch fixture

[Repeated slider taps](slider-retaps/README.md) kept the native lens raised across 24 immediate contacts on iPhone and iPad. The [Web replay](slider-retaps/README.md#web-replay) checks lift and callbacks at the recorded delivery times. The [Mac comparison](ordered-depth/README.md) measures direct mouse tracking and thumb width separately.

A [separate 0.3 repeat](touch-0.3/README.md) covers 36 drags on iPhone and iPad under standard and reduced motion. Its 1,135 touch samples and the clock-reset investigation are kept separate from the aggregate below.

The [64 recordings](contacts.json) count each device and condition separately. The latest eight add 72 interleaved button holds and 64 control contacts to the previous 1,044. The slider repeat uses 16 drags from these control recordings. They count once.

| Fixture | Recordings | Contacts | Moved | Initially still ≥400 ms |
| --- | ---: | ---: | ---: | ---: |
| Controls, including standard and reduced motion | 12 | 152 | 128 | 136 |
| Menu | 4 | 72 | 28 | 20 |
| Presentations | 4 | 40 | 4 | 4 |
| Tabs, four rounds | 16 | 464 | 320 | 400 |
| Slider optics | 4 | 28 | 16 | 24 |
| Button drags | 4 | 96 | 96 | 96 |
| Single, double and triple button taps | 8 | 144 | 0 | 0 |
| Independent button holds | 8 | 144 | 0 | 12 |
| Stepper | 4 | 40 | 24 | 24 |
| **Total** | **64** | **1,180** | **616** | **716** |

Quiet time runs from contact to first recorded displacement or lift. A hold followed by a drag can count in both columns. No contact ended in a system cancel. A button declining to activate after an outside lift is a different event. Menu commands can receive events in other windows, so the counts describe the host window only. Catalog input and AppKit simulation are separate.

In the JSON, `bindingChanges` counts contacts with a changed reading in each sampled phase. A change first visible at lift may have happened during a hold. The [stepper trace](stepper/README.md) records every setter call for that reason.

The [0.3 slider return fixture](slider-returns-0.3/README.md) adds 28 contacts across four recordings, tracked separately from the earlier inventory. The 252 pt continuous slider stayed at its value during a stationary grip, a rail tap and a rail hold. A separate fast drag back from the upper limit finished at different values on iPhone and iPad. The [independent repeat](slider-returns-0.3/repeat/README.md) adds another 28 contacts. All 16 fresh drags have usable timing. The [Web replay](slider-returns-0.3/web/README.md) compares the settled labels and checks the event sequence through lift.

## Shared motion

Run [`scripts/check-apple-springs`](../../../scripts/check-apple-springs) from a Mac checkout with Xcode 27, XcodeGen, Rust, Node and one available iOS 27 simulator of each family. Shut down UTM guests first. The command builds the touch fixture and XCTest bundle in a temporary directory, then compares the spring solvers on macOS, iPhone and iPad in turn. It selects idle simulators and shuts down only the ones it boots. The command prints the report directory under `target/`. A failed comparison exits with a nonzero status.

The December 30 local [build](springs/versions.txt) passed on [macOS](springs/macOS.txt), [iPhone 17](springs/iPhone.txt) and [iPad A16](springs/iPad.txt). The input here consists of scripted position and velocity samples. The separate [WKWebView drags](../../performance/live-bands/README.md#packaged-controls-on-iphone-and-ipad) used XCTest gestures on the simulator.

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

**[Glass buttons](buttons/README.md).** Across three sizes, all 48 phone drags and 18 of 48 tablet drags fired once. The face stayed enlarged even when SwiftUI declined the action. Two drags exceeded the 100 ms alignment limit. On the other 94, press width error fell from 1.508 to 1.110 pt with continuous loading. Release error stayed at 1.279 pt. SwiftUI fired once for each of 144 short taps and 144 independent holds.

SwiftUI and Web agreed on growth above 1 pt in 64/72 rapid sequences, 70/72 original holds and 72/72 fresh holds. On the [fresh captures](buttons/README.md#return-during-a-rising-press), a speed-dependent return reduced WebKit’s mean absolute width error from 2.263 to 1.553 pt and the 95th percentile from 8.208 to 5.354 pt. At 75 ms the return’s 95th percentile rose from 3.251 to 3.409 pt. On [another 72 taps](buttons/README.md#rapid-re-grips) all 72 actions fired once. The revised pressure curve cut WebKit’s mean width error during second and third touches from 3.015 to 1.791 pt. Growth above 1 pt still agreed on only 30 of 36 sequences. Across all 7,787 recorded timestamps Rust and Web predicted the same width gain within 0.000001 pt. The painted label, actual frame delivery, browser activation and drag cutoff still need review.

**[Progress and capacity](../indicators/compact/README.md).** Both simulator layouts showed a 4 pt track with the same proportional fill. Mac and Web now share the track treatment across both indicators. Their settled fills matched the reference spans at 25% and 75%. Check moving fills separately.

**[Sliders](sliders/README.md).** With [delivered pickup and momentum](../../../ports/web/README.md#let-a-slider-coast-after-lift), 16/16 original and 16/16 [repeat landings](sliders/repeat/README.md) came within 0.5 pt in all three browsers. The repeat had 563 post-lift readings with 0.145 pt mean absolute error. At the same input event the moving values could still differ by 12.33 pt. Aligning to the preceding Web packet removed that difference. The repeat did not reproduce the pair of tablet moves that informed the 26.5 pt pickup. The default precise mode stops at lift and missed all eight fast landings again.

**[Steppers](stepper/README.md).** Eight stationary 5.25 s holds made 43 changes each. Median intervals fell from 502.01 ms for steps 1–5 to 101.76 ms for 6–20 and 51.97 ms thereafter. Crossing halves reversed direction and leaving the group stopped the repeats. The opt-in Web `touchRepeat` mode reproduced 43 changes per synthetic 5.25 s hold in each engine. Rust uses the same intervals with `.touch_repeat(true)`. Its deterministic test reached 43 changes. The separate AppKit stepper replay passed 34 frames and 10 callbacks. The [scrolling replay](handoff/README.md) recorded 240 native contacts on iPhone and iPad. The [Mac stepper replay](stepper/README.md#scrolling-host) added 23 observations and six edits in a scrolling viewport. Physical touch and Web scroll handoff remain open.

The [two-drawable Mac comparison](slider-pacing/README.md) follows the thumb through fast travel, reversals and release. Advancing a display-link frame reduced mean center error on both continuous and stepped drags. Three drawables still tracked closer to SwiftUI. In a [follow-up with a stretched thumb](slider-return/README.md), mean moving release width error fell from 0.823 to 0.442 pt. All eight re-grip groups improved over the next 220 ms. The reversal and early stretch remain open.

The [Mac Settings replay](settings/README.md) checked 13 states and eight window-return checkpoints per configuration. With Keyboard Navigation off, both apps kept the profile field active through a slider drag and Escape. Typing and deleting a character after release confirmed the input route. The [settled slider comparison](slider-geometry/README.md) matched 60 thumb centers, 24 rail endpoints and 126 tick centers at 2×.

On Mac the simulated AppKit sequence covered 466 states and 118 callbacks across eight examples. The opening menu previously clipped five of 76 accessibility row heights below 44 pt. Reading the viewport before the animated paint mask kept all 76 at 44 pt. The packaged slider passed increment, decrement, rounding and clamping. Both library window returns and nine toolbar phases passed. Separate Metal pointer captures gave mean slider width errors of 0.529 pt in light and 0.438 pt in dark appearance. These checks do not establish physical touch equivalence or platform-wide verification.

## Mac switch travel

The [first](mac-switch-first.json) and [reverse-order](mac-switch-reverse.json) complete runs include 48 crossings and 12 reversals. Center and span errors averaged 0.736 and 0.334 pt. The crossing time difference averaged 10.53 ms and reached 26.39 ms. Mean center errors at 90, 150 and 230 ms reversal delays were 0.581, 0.658 and 0.541 pt respectively. Comparing the held face and the darkest rim positions separately keeps a timing miss visible.

Some earlier concurrent captures missed required frames, including an entire press in a 691 ms gap, or failed to reach the target during reversal. The results above are from repeats with fewer concurrent jobs. The ordinary check then passed 36 phases per appearance. These repeats cannot establish behavior under load.
