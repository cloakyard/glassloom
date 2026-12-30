# Switch crossings at release

A drag can cross the midpoint with its last event. Mouse-up and touch-end already requested the correct value, but skipping the last move changed the thumb’s initial speed. The [shared switch](../../../crates/glassloom/src/switch.rs) now supplies the missing crossing at the release timestamp. Clicks and rail holds retain their original behavior.

## Input timing

The Rust test compares a separate final drag sample and release against one release carrying the same coordinate. It starts on both sides, with mouse and direct-touch gestures, crossing outward or returning. The last two samples are 0, 8, 90, 150 or 230 ms apart. Each of the 40 gestures checks 9 frames from release through 720 ms.

Before the fix the center differed in 240 of 360 samples. The largest difference was 1.547 pt at 120 ms after returning on lift, 8 ms after crossing outward. All 360 frames now match exactly, including lift, stretch, track shading and the request for another frame. A second test catches the release before the next paint across both host responses and all three motion settings. These numbers measure sensitivity to input grouping in Rust.

## SwiftUI comparison

On macOS 27.3.1 (26C91), the [shared fixture](../../../reference/interaction/SwitchReplay.swift) used application-local mouse and keyboard events at 2× in Light and Dark with standard contrast, transparency and motion.

The [main replay](motion.json) passed all 36 phases and seven changes in each appearance. Across the eight comparisons of held drags, the mean absolute error per comparison ranged from 0.243 to 1.250 pt for the thumb center and 0.278 to 0.431 pt for rim span.

The [release replay](lifecycle.json) matched all six final outcomes in each appearance, including changes on lift, interrupted drags and a replacement during contact. The following two cases both start with the switch off. Positions are in points relative to the track center. Positive values point right.

| Last crossing at release | Appearance | SwiftUI at 40 ms | GPUI at 40 ms | Final value |
| --- | --- | ---: | ---: | --- |
| Return to the original side | Light | −8.25 | +8.25 | Off |
| Return to the original side | Dark | −8.25 | +9.75 | Off |
| Commit the other side | Light | −8.50 | −8.75 | On |
| Commit the other side | Dark | −8.25 | −8.50 | On |

**The return still differs.** In both appearances the SwiftUI rim moved from +10 to −8.25 pt by the 16 ms reading. GPUI kept a continuous spring. The committed move had a 0.25 pt center difference at 40 ms in both appearances.

[All 44 readings](release.csv) use the [rim detector](../../../scripts/switch_recording.py) on the last frame captured by each sample time, measured from the release command. A negative frame time means the last visible image preceded release. The stationary SwiftUI hold before the rightward crossing produced no new frame for about half a second. The last two columns record the value at the end of the release phase.

## Does direction matter?

The [SwiftUI follow-up](mirror.py) repeated both releases twice from Off and twice from On in each appearance. It reflected all three mouse coordinates about the track center. [The 176 readings](mirrored.csv) distinguish a return from a change in these sequences.

- All eight returns started 10–10.25 pt into the opposite side. Seven were back on the original side by the 16 ms reading and all eight by 24 ms, already 8–8.25 pt from center.
- All eight commits started 9 pt into the original side. They had moved only 0.25–0.75 pt toward the opposite side by 40 ms. None had crossed by 90 ms.

The fast return occurred in both directions and appearances. These cases use a 370 ms preview before lift. Short previews, separate final moves and a new grip during return still need a matched comparison. The follow-up measured SwiftUI alone.

## Capture conditions

The first centered runs were invalid. A floating panel covered the test window. The GPUI window stayed key and accepted input but its display link stopped. A diagnostic run recorded one GPU submission through the entire drag sequence. Repositioning the same window restored drawing. Both fixtures now use the same left edge of the display’s visible area and reject full occlusion before and after capture.

Physical touch, iPhone and iPad rendering, sub-frame timing and the effect of occlusion during a recording remain unverified here.

## Repeat

Run from the repository root. The comparisons require an unobstructed Mac display and open their own windows.

```sh
cargo test --locked -p glassloom --lib switch::tests
cargo build --locked -p glassloom-probe
scripts/compare-switch --lifecycle "${CARGO_TARGET_DIR:-target}/debug/glassloom-probe"
scripts/compare-switch "${CARGO_TARGET_DIR:-target}/debug/glassloom-probe"
python3 evidence/verification/switch-release/mirror.py target/switch-mirror-new
```
