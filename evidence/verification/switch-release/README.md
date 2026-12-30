# Switch crossings at release

A drag can cross the midpoint on its last event. The [shared switch](../../../crates/glassloom/src/switch.rs) uses the drag spring if that crossing changes the setting. For an unchanged setting the mouse event sequence matters. If the thumb still previews the opposite side and only mouse-up returns to the original side, the preview disappears and the raised lens lowers over the original value. A separate move back keeps the spring even when it shares a timestamp with mouse-up.

This exception applies only to the ordinary glass animation with a mouse. Touch retains the spring until we have matching iOS or iPadOS evidence. The reduced-motion settings, host callbacks, clicks and rail holds keep their earlier behavior.

## SwiftUI comparison

The [fixture](../../../reference/interaction/SwitchReplay.swift) ran on macOS 27.3.1 (26C91) with application-local mouse and keyboard events at 2× in Light and Dark. Contrast, transparency and motion used the standard settings. Both the [previous](lifecycle.json) and [revised](return.json) release tests matched all six SwiftUI outcomes per appearance. Neither reported a change on return.

In this case the switch began off. The mouse dragged right for a preview, then released on the left without a final move. These are absolute thumb center differences against the SwiftUI run paired with each build, in points.

| Appearance | Time after release | [Earlier spring return](release.csv) | [Revised preview return](return.csv) |
| --- | ---: | ---: | ---: |
| Light | 40 ms | 16.50 | 0.75 |
| Dark | 40 ms | 18.00 | 18.25 |
| Light | 50 ms | 15.75 | 0.75 |
| Dark | 50 ms | 17.50 | 0.75 |
| Light | 90 ms | 13.50 | 0.25 |
| Dark | 90 ms | 14.75 | 0.50 |

**The first visible return still lagged SwiftUI.** In both appearances SwiftUI was back on the original side by the 16 ms reading. GPUI returned by the 32 ms reading in Light. In Dark, no frame was captured between −15.044 ms and +47.866 ms. The earlier image therefore remained in the 40 ms measurement. The frame timestamps alone cannot identify the cause of that gap.

A [Dark GPUI repeat](repeat-dark.csv) against the same SwiftUI recording matched all six outcomes. The returned thumb was visible at +26.170 ms, with a 0.75 pt difference at the 40 ms reading. This repeat retains the original Dark comparison above.

The [ordinary replay before](motion.json) and [after](return-motion.json) passed 36 phases and seven changes per appearance. Across eight held drag comparisons, the revised mean absolute error per comparison was 0.431–1.167 pt for the thumb center and 0.319–0.486 pt for rim span. The earlier ranges were 0.243–1.250 and 0.278–0.431 pt. The ordinary drag code did not change.

The CSV files use the [rim detector](../../../scripts/switch_recording.py) on the last frame captured by each sample time. Negative timestamps mark frames captured before release. Center offsets are positive to the right. The final two columns give the values at the end of the release phase. The rightward commit samples also appear in both files.

## What triggers the fast return?

Two SwiftUI-only comparisons used the same fixture, reflecting all three mouse coordinates about the track center.

- [Mirrored returns and commits](mirrored.csv) covered both initial states twice per appearance. All eight returns started 10–10.25 pt into the opposite side. Seven were back on the original side by the 16 ms reading and all eight by 24 ms. The eight commits had moved just 0.25–0.75 pt from their starting position by 40 ms. None had crossed by 90 ms.
- [Moves before mouse-up](prelift.csv) compared four releases without a return move and 20 with one, requesting gaps of 0, 8, 16, 40 and 100 ms. All four returns without a move reached the original side by the 16 ms reading. All 20 with a move still showed the preview side then. Even with no requested wait, the two commands were 0.013–0.036 ms apart and the thumb remained 8.75–9 pt into the preview side at 40 ms. The runtime checks the actual input sequence without a timing threshold.

## Rust verification

The first sweep exposed center differences of up to 1.547 pt between releasing directly and sending an explicit move first. Matching both event sequences initially fixed the missing drag impulse. The SwiftUI follow-up above showed that a mouse return needs its own expectation.

Of 360 timed samples in the current Rust sweep, 270 must match an explicit final move and 90 must match lowering the lens over the original setting. All passed, including lift, stretch, track shading and the request for another frame. Ten additional mouse returns with a separate move kept their spring and requested no value change. Re-grip tests cover both host responses and all three motion settings.

## Capture conditions

The first centered runs were invalid. A floating panel covered the test window. GPUI stayed key and accepted input while its display link stopped. A diagnostic run recorded one GPU submission through a drag sequence. Moving the window restored drawing. Both fixtures now use the same left edge of the visible area and reject full occlusion before and after capture.

The SwiftUI comparisons used a 370 ms preview before the last crossing. Shorter previews, physical touch, non-Mac desktop rendering, system Reduce Motion and re-gripping during this return still need matched measurements.

## Repeat

These commands require a Mac with an unobstructed display and the measurement dependencies. Run them from the repository root. The earlier replay used `a00f8ab01` and the revised replay used the switch in `ad4ab3a39`. Use a fresh output directory for each SwiftUI-only replay. Replace LIFECYCLE_DIRECTORY with the directory printed by the first comparison.

```sh
cargo test --locked -p glassloom --lib switch::tests
cargo build --locked -p glassloom-probe
scripts/compare-switch --lifecycle "${CARGO_TARGET_DIR:-target}/debug/glassloom-probe"
scripts/compare-switch "${CARGO_TARGET_DIR:-target}/debug/glassloom-probe"
python3 evidence/verification/switch-release/mirror.py --paired LIFECYCLE_DIRECTORY
python3 evidence/verification/switch-release/mirror.py target/switch-mirror-new
python3 evidence/verification/switch-release/mirror.py --prelift target/switch-moves-new
```
