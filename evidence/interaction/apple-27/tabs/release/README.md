# Following the finger through tab release

When the finger lifts during travel, the lens can still be catching up. The grip now finishes that part of the motion at its own speed. The selection spring handles the remaining distance and the width change. The grip contribution fades to zero as the contact settles. A short movement after a long hold starts fresh, including when the browser skipped the intervening paints.

Both Web and [GPUI](gpui/README.md) use this rule. The remaining travel is bounded by the distance to the finger, the distance to the destination and the steady lag of a critically damped spring, twice the speed divided by its angular frequency. Only motion toward the destination contributes. The two implementations protect the outer edge differently. Web limits the extra translation to the available room at lift. GPUI checks the moving bounds at each sample.

## Matched SwiftUI observations

Xcode 27.3 drove iPhone 17 and iPad (A16) simulators running iOS and iPadOS 27.3 (24C64) in portrait, light and dark, with standard motion, contrast and transparency. The [four recordings](captures.json) contain 148 gestures, including 32 changes of course with binding checks. The contact clock identified 286 of the first 288 requested release frames on those 32 paths. The optical comparison additionally requires a readable rim and both Web lenses.

The spring model used [earlier recordings](../timing/README.md) for calibration. The new movies were reserved for comparison. A separate synthetic rail test prompted the final edge constraint. We rescored both builds on the same movies after adding it. WebKit 27.2 on macOS 27.3.1 replayed the delivered samples against `6c6ed62c` and `66bad077`. The table gives mean absolute horizontal errors in points. Width was identical across Web builds.

| At release | Matched / requested | Center before → after | Width |
| --- | ---: | ---: | ---: |
| [iPhone turns and continuations](iPhone-turns.json) | 122 / 144 | 3.142 → 1.685 | 5.400 |
| [iPad turns and continuations](iPad-turns.json) | 125 / 144 | 3.990 → 3.421 | 4.135 |
| iPhone delayed | 65 / 122 | 2.455 → 1.055 | 3.724 |
| iPad delayed | 62 / 125 | 5.037 → 4.562 | 3.983 |
| [iPhone sweeps](iPhone-landings.json) | 153 / 180 | 3.175 → 2.374 | 3.531 |
| [iPad sweeps](iPad-landings.json) | 154 / 180 | 4.210 → 3.722 | 3.691 |
| iPhone holds | 62 / 72 | 0.461 → 0.461 | 1.612 |
| iPad holds | 58 / 72 | 0.484 → 0.484 | 7.455 |

The delayed replay waits up to 80 ms before handling press and lift. Its denominator is the eligible recorded pairs. The two delivery modes can have different surviving frames. Neither Web press nor drag means changed. Recorded drag center errors were 6.333 and 4.874 pt on turns and 2.500 and 2.866 pt on sweeps for iPhone and iPad respectively.

Across the eight turn paths in each appearance, release center error fell in all 16 iPhone cases and 14 of 16 iPad cases. On iPad, Map → Pins → Destinations moved ahead of the recording. Mean error increased 1.436 pt in light and 0.849 pt in dark. Fast forward sweeps also worsened slightly on iPhone in dark (0.137 pt) and iPad in light (0.231 pt). The conservative edge constraint increased the iPad turn mean from 2.682 to 3.421 pt compared with the intermediate build.

### Two visibly incorrect rim fits

The player flags jumps larger than the narrowest tab between matched release frames. This check only uses the simulator geometry and native pixels. Both iPad light frames below show the selection around Pins near x = 508. The fitted center instead jumps to another part of the bar as the lens fades. **Both remain in the table.** The last column shows sensitivity to omitting that one observation from each build.

| Path | Frame | Fitted center | Remaining pairs | Center before → after |
| --- | ---: | ---: | ---: | ---: |
| Destinations → Map → Pins | 6050 | 393.0 | 124 | 3.112 → 2.534 |
| Sweep from Map to Pins | 3434 | 330.5 | 153 | 3.079 → 2.588 |

## Browser behavior and limits

In recorded and delayed modes, each of Chromium 161, Firefox 162 and WebKit 27.2 matched all 148 selections and 112 change callbacks, with no early commits. The [controlled timing cases](../../../../../site/scripts/test-tab-clock.mjs) improved from 32 to 40 of 40 per engine. The 37 shared contact cases stayed green. A [separate edge test](edges.json) compared the intermediate build (`2b7505c8`) with the final constraint. A 158 pt marker shrinking to 52 pt previously crossed the boundary by 0.667–0.683 CSS px in all 36 trials. All 108 cases across three width pairs now stay within bounds in both directions.

Follow the [replay instructions](../../../../../docs/integration.md#compare-tab-motion-on-mac) to record the simulator crops. Add `#inspect` to either offline player URL to jump to the flagged fit. To check the saved measurements without movies, run both commands from the repository root.

```sh
python3 scripts/review-tab-turns.py evidence/interaction/apple-27/tabs/release
python3 scripts/review-tab-turns.py evidence/interaction/apple-27/tabs/release --landings
```

This compares horizontal bounds against a separate Web clock. GPUI results use the controller's analytical position. Physical touch, end-to-end display latency, vertical deformation and refraction remain open.
