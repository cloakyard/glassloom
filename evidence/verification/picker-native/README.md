# Segmented picker during updates

On December 28, 2026, the [native inspector](../../../docs/agent-inspection.md#inspect-native-controls-on-macos) exercised the Rust picker in a hidden 360 × 200 pt Metal window at 2× on macOS 27.3.1 (26C91), Apple M2 Max. We used Light appearance, simulated window activation, GPUI mouse and key events and synthetic contacts through the touch recognizer. Reduce Motion, Reduce Transparency and Increase Contrast were off.

## Replacing a choice

[Fourteen new scenarios](choice.json) kept three 64 pt segments fixed while replacing a label. On the earlier picker from `de65a24a8`, 11 stale gestures changed the selection. The revised picker rejected all 11. Changing an unrelated option preserved both drags and the keyboard cursor. Each of the 14 cases ended with exactly one intended change. The expanded suite went from 34 to 45 passing scenarios out of 45, with 3,456 checks across 350 frames on each build.

| Gesture | Earlier | Revised |
| --- | --- | --- |
| Drag from Near to Far and replace Near | [Far stays pressed](touch-choice-origin-replace-before.png) | [Press tint clears on the first updated paint](touch-choice-origin-replace-after.png) |
| Replace Far, restore it and release the mouse | [Far selected](mouse-choice-restore-late-up-before.png) | [Near stays selected](mouse-choice-restore-late-up-after.png) |
| Move the keyboard ring to Mid and replace Mid | [Ring follows the new choice](key-choice-replace-replace-before.png) | [Ring returns to Near](key-choice-replace-replace-after.png) |

The [picker](../../../crates/glassloom/src/picker.rs) checks only the active indices and their accessible labels. It keeps the current render’s label vector for the next comparison and shares it with the AppKit peer. Changes behind an identical index and label, or changes reversed between paints, cannot be detected. An app can change the picker ID to give a new set of choices a fresh interaction state.

The [SwiftUI comparison](../picker-mac/README.md) covers disabled options, pointer selection, keyboard navigation and a known difference on Escape. The replacement tests cover Glassloom host updates independently. Physical input, speech, focus in an active window, other picker styles and Windows and Linux behavior still need comparison.

## Returning to the pickup point

The [shared picker fixture](../../../reference/inspection/scenes.rs) uses the same 85 × 48 pt material choices and 60 pt glass plate as [Aperture](../../../crates/glassloom/examples/aperture.rs). Each grip starts 8 pt to the right of the segment center. The pointer crosses a divider and returns to the exact starting coordinate. Previously the picker treated zero displacement as a stationary press and started a spring from the last position. A drag now keeps control of the capsule through zero. An initial stationary press still leaves the selection in place.

In [six mouse and touch replays](shared.json), the first frame back at the pickup point missed by 85 pt in all six cases on `8565c467f`. The revised frames matched all six expected centers. All 40 center samples matched the expected position and each gesture changed the selection once on release. The full picker suite passed 51 of 51 scenarios, up from 45 of 51, with 3,790 checks across 390 frames. All 350 PNGs from the 45 earlier scenarios retained their SHA-256 hashes after the motion change.

| Input | Earlier | Revised |
| --- | --- | --- |
| Touch Regular, drag to Frosted and return | [Capsule remains at 265 pt](touch-shared-return-pickup-before.png) | [Capsule returns to 180 pt](touch-shared-return-pickup-after.png) |
| Press Clear with the mouse, drag to Regular and return | [Capsule remains at 180 pt](mouse-shared-unselected-pickup-before.png) | [Capsule follows the grip to 95 pt](mouse-shared-unselected-pickup-after.png) |

The [probe](../../../reference/inspection/main.rs) measures a scanline 18 pt below the center, clear of the text. It finds the midpoint of the outer crossings halfway between the resting plate and the selected fill. Live checks allow 1 pt error. This measures the rendered position on a uniform backdrop. The [paired SwiftUI study](../../interaction/aperture/swiftui-27/README.md) covers resting shapes. Comparing these exact reversals to SwiftUI with matching input and measuring display latency remain open.

## Recheck

Run the first command in a logged-in Mac session. The others grade saved results.

```sh
python3 scripts/inspect-macos.py suite native/range --jobs 3 --capture frames --json
python3 -m unittest scripts.test_inspect_macos.Inspection.test_picker_choice_replacement
python3 -m unittest scripts.test_inspect_macos.Inspection.test_picker_shared_capsule_reversal
python3 scripts/verify-picker-interruptions.py
```

## Catching a moving capsule

Dragging Regular 38 pt leaves the grip inside its segment. Lift there and the capsule springs back toward its center. After 45 ms the capsule still crosses the divider. A new press can land on the same visible capsule from either side, even though the two hit targets have different values.

The [eight replays](catch.json) pressed 25 or 50 pt from the center, moved another 15 pt outward, reversed to the pickup point and released over the far option. They used the Aperture fixture in Dark appearance on macOS 27.3.1, with the same hidden 2× Metal window, GPUI mouse and synthetic touches as above. Each test measures the capsule again before the second press. The recorded position supplies the expected starting point, so the test does not require a particular spring speed.

| Movement | Earlier build at 81e88634c | Revised picker at 1b1790fea |
| --- | --- | --- |
| Touch inside Regular, going right | [209 pt](touch-shared-catch-inner-right-returning-before.png) to [195 pt](touch-shared-catch-inner-right-resume-before.png) | [209 pt](touch-shared-catch-inner-right-returning-after.png) to [224 pt](touch-shared-catch-inner-right-resume-after.png) |
| Mouse over Clear, going left | [151 pt](mouse-shared-catch-outer-left-returning-before.png) to [95 pt](mouse-shared-catch-outer-left-resume-before.png) | [150.5 pt](mouse-shared-catch-outer-left-returning-after.png) to [135.5 pt](mouse-shared-catch-outer-left-resume-after.png) |

The earlier build failed all eight resumed drags, although every final selection was correct. The revised picker kept the capsule stationary on pickup, moved it 15 pt and reversed exactly in all eight. It committed once at lift. All 445 frames in the other 64 cases matched their earlier SHA-256 digests. The suite passed 72 cases and 5,050 checks on the revision. The archive records the rendered centers at 2× and identifies both binaries and input snapshots. It does not measure event latency, a physical touchscreen or SwiftUI's mid-return behavior.

Run `python3 scripts/inspect-macos.py suite native/range --capture frames` to collect all the checkpoints. For a single reversal use `python3 scripts/inspect-macos.py run native/range --scenario touch-shared-catch-inner-right --capture frames`. Compare `capsuleCenterPt` at `returning`, `catch`, `resume` and `reverse`.
