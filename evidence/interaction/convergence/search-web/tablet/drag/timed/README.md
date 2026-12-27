# Replaying the contacts delivered to a wide tab bar

**The lens now opens after the finger slows down.** In the earlier Web build, finger speed widened the glass immediately. On the slower return this made the lens too wide while moving and too narrow while the finger rested. The [shared dock](../../../../../../../ports/web/editor-dock.mjs) now uses the distance travelled in slot widths to load two responses. Pressure decays over half a press period and the spring carries momentum through the turn. Their difference starts at zero, so a new input packet can change momentum without an abrupt change in width.

The wave applies to default wide touch docks. A custom shape duration or a slow switch can opt out. The selection still changes once, at lift. The [ordinary dock test](../../../../../../../site/scripts/test-tab-landing.mjs) checks 81 and 128 px tabs, reversed layout with skipped paints, cancellation, reduced motion and release. The [browser contact tests](../../../../../../web/inspection/contacts/README.md) check input routing separately.

## Measured turns

The [native study](../../../../search-apple/drag/timed/README.md) captured synthetic continuous touches on four disposable iPad A16 simulators with iPadOS 27.3, portrait, light appearance and 820 × 1180 pt bounds at 2×. Chromium 161.0.8219.4 replayed the contacts with synthetic pointer events at the same coordinates and app receipt times on macOS 27.3.1 with Apple M2 Max graphics. All eight turns kept the page unchanged during contact and selected the middle destination at lift.

The first four turns paired the slower and faster sweeps with 200 and 100 ms pauses. We fixed the spring response before measuring the four independent turns with those pauses exchanged. Each row compares the same resolved SwiftUI contours with submitted WebGPU geometry from `glassloom-7bc8dc7574fb4452` and `glassloom-92b4eda1a504fc45`. Errors are mean absolute differences in points. The outward phase starts after the first move and includes the pause. The reverse phase starts after the first returning contact and ends at lift.

| Recording | Phase | Poses | Width error before → after | Center error before → after |
| --- | --- | ---: | ---: | ---: |
| Original pauses | Press and hold | 111 | 4.64 → 4.64 | 11.48 → 11.48 |
| | Outward | 96 | 7.49 → 4.08 | 8.68 → 8.69 |
| | Reverse | 101 | 6.86 → 2.23 | 5.57 → 5.57 |
| | After lift | 261 | 2.22 → 2.21 | 2.84 → 2.84 |
| Exchanged pauses | Press and hold | 122 | 4.51 → 4.51 | 10.00 → 10.00 |
| | Outward | 90 | 8.29 → 4.38 | 9.13 → 9.14 |
| | Reverse | 105 | 8.07 → 3.78 | 5.69 → 5.69 |
| | After lift | 256 | 2.40 → 2.44 | 2.67 → 2.67 |

Both width means improved on every turn. The worst reverse width error fell from 15.83 to 7.45 pt on the first four and from 16.77 to 9.47 pt on the independent four. The worst reverse center error is still 30.22 pt. Only seven outward contours were measurable on the second fast recording in the first set. Unresolved poses remain in the viewer.

| Replay | Previous WebGPU | Revised WebGPU | Revised WebGL 2 | Solid fallback |
| --- | --- | --- | --- | --- |
| Original pauses | [551 submissions](previous.json) | [551 submissions](webgpu.json) | [Metal](webgl.json) | [Three engines](opaque.json) |
| Exchanged pauses | [536 submissions](../dwell/previous.json) | [536 submissions](../dwell/webgpu.json) | [Metal](../dwell/webgl.json) | [Three engines](../dwell/opaque.json) |
| Earlier inferred clock | [426 submissions](../turn/previous.json) | [426 submissions](../turn/webgpu.json) | [Metal](../turn/webgl.json) | [Three engines](../turn/opaque.json) |

The two GPU backends agreed within 0.021 pt at every scored frame. No Web tick submitted twice. The idle checks found no callbacks or draws. This comparison counts submissions, leaving GPU duration and physical delivery latency open. The solid fallback in Chromium, WebKit 27.2 and Firefox 162.0.1 lacks the extra glass expansion. Mean reverse width errors were 16.62 and 13.54 pt on the two timed sets.

## First response

The old clock put touch-down 14.7–59.0 ms late on the eight instrumented recordings. On the new clock Web was farther toward the destination in all 45 measurable poses within the first 100 ms. Mean signed Web minus SwiftUI center offsets were −48.51 pt for the first four turns and −35.65 pt for the exchanged pauses. The largest difference was 80.70 pt. The video clock fit had a peak residual of 25.7 ms. Comparing submitted geometry to a presented frame mixes rendering latency with lens motion. We kept the launch timing unchanged. Capture presented Web frames on the same device before adjusting it.

The [earlier four takes](../README.md) still use an inferred clock. Replaying those exact frames reduced mean outward width error from 5.14 to 3.85 pt and reverse width error from 6.83 to 2.56 pt. Mean center errors stayed at 5.51 and 4.43 pt. The largest outward center error grew from 26.93 to 27.05 pt. The original 138.75 pt launch discrepancy remains visible in that comparison.

## Reproduce

Run from the checkout with Pillow, NumPy and the site dependencies installed. The Python commands regrade saved results and create portable viewers. The Node commands run the packaged fallback in all three engines. Use the [hardware options](../README.md#replay-a-new-build) with the same gesture flags to capture fresh GPU results.

```sh
python3 scripts/check-search-drag-clock.py
python3 scripts/check-tablet-drag.py --timed --viewer target/search/timed.html
python3 scripts/check-tablet-drag.py --dwell --viewer target/search/dwell.html
python3 scripts/check-tablet-drag.py --compare evidence/interaction/convergence/search-web/tablet/drag/turn
node site/scripts/test-search-tablet.mjs --timed-drag
node site/scripts/test-search-tablet.mjs --dwell
```
