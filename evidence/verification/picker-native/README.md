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

## Recheck

Run the first command in a logged-in Mac session. The others grade saved results.

```sh
python3 scripts/inspect-macos.py suite native/range --jobs 3 --capture frames --json
python3 -m unittest scripts.test_inspect_macos.Inspection.test_picker_choice_replacement
python3 scripts/verify-picker-interruptions.py
```
