# Holding a menu command through a mouse click

Press **Notes** with a finger, then click **Map** with a mouse while the finger stays down. The highlight used to jump to Map, which ran on mouse release. The [shared menu](../../../../crates/glassloom/src/menu/contact.rs) now consumes the competing press before a row can arm or an outside click can dismiss the panel. Lifting the finger runs Notes exactly once. Cancelling the touch clears the highlight and lets the next mouse press select a command.

| Input | Before | After |
| --- | --- | --- |
| Press Map while holding Notes | ![Map takes the highlight](map.png) | ![Notes stays highlighted](notes.png) |
| Release the mouse | ![Map runs and the menu closes](closed.png) | ![Notes stays highlighted](notes.png) |
| Cancel the touch | ![Menu already closed](closed.png) | ![The highlight clears and the menu stays open](cancelled.png) |

## Mac replay

On December 30, 2026 the [expanded menu fixture](../../../../reference/inspection/menu.rs) passed **38 of 42 scenarios before the fix and all 42 after**. Each run made 3,106 checks across 409 checkpoints. Both used the same fixture on `da25c30a4`. Only the menu contact implementation changed. The [paired traces](replays.json) record the input, callback counts, visible glass panels and frame hashes.

The four new scenarios click another command, click outside, click the held command or cancel the touch after a competing click. All four kept the same frame hash from the touch down through the mouse release on the corrected build. Clicking the held command previously ran it too early, even though the final value looked correct.

The Apple M2 Max ran macOS 27.3.1 with Metal in Light appearance at 2×. The hidden menu window measured 360 × 200 pt. GPUI received simulated direct touch, primary mouse and keyboard input with simulated window activation. Reduce Motion, Reduce Transparency and Increase Contrast were off. Physical touch, assistive technology, other platforms and comparison with SwiftUI remain unverified for these sequences.

## Repeat

```sh
python3 scripts/inspect-macos.py suite native/menu --capture frames --jobs 3 --json
python3 -m unittest scripts.test_inspect_macos.Inspection.test_menu_touch_owner
```

The first command runs on a Mac. At `mouse-up`, expect one panel, zero callbacks and the same highlight as at `held`. The second command verifies the saved results offline.

## Full Mac replay

The same corrected inspector passed **455 scenarios across 16 scenes** with three workers and failure-only capture. The suite ran 33,346 checks across 3,522 checkpoints. This verifies offscreen state and rendering. It does not measure display timing.

| Scene | Passed scenarios | Checkpoints | Passed checks |
| --- | ---: | ---: | ---: |
| native/context | 22 | 168 | 1710 |
| native/menu | 42 | 409 | 3106 |
| native/split | 21 | 137 | 1191 |
| native/scroll | 4 | 43 | 446 |
| native/stepper | 31 | 238 | 2230 |
| native/range | 72 | 533 | 5050 |
| native/check | 31 | 176 | 1848 |
| native/toggle | 16 | 59 | 470 |
| native/command | 35 | 287 | 3004 |
| native/tabs | 18 | 136 | 1099 |
| native/views | 32 | 279 | 2694 |
| native/strength | 31 | 266 | 3391 |
| native/timeline | 30 | 233 | 2076 |
| native/soundings | 55 | 402 | 3110 |
| native/library | 3 | 31 | 338 |
| native/studio | 12 | 125 | 1583 |

Run `python3 scripts/inspect-macos.py suite --capture failure --jobs 3 --json`. Count each scene’s successful entries in `results` and sum the lengths of `observations.checkpoints` and the individual `checked` fields. The source and executable hashes match the `after` entry in [replays.json](replays.json).
