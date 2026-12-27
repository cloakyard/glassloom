# Holding and sliding a standalone glass button

In the earlier December 27, 2026 run the hidden Mac inspector passed all 12 Soundings button scenarios, with 940 checks across 93 frames. The five new direct-contact scenarios contributed 496 checks and 47 frames. The [receipt](replays.json) contains the input and build fingerprints, contact routes, action counts, measured lens widths, face and counter comparisons, and PNG hashes.

The same inspector with only [button.rs](../../../../crates/glassloom/src/button.rs) and [touch_lift.rs](../../../../crates/glassloom/src/button/touch_lift.rs) restored from `47fd59363` passed the seven existing scenarios but failed all five new ones. Each initial slide started scrolling, even though both samples were inside the button. The [previous button](before.png) returned to 92 pt while the finger was still down. The [updated button](travel.png) stayed 108 pt wide.

## What the replay checks

Each new scenario presses at (180, 82), waits 200 ms, moves to (198, 82) and waits another 220 ms. The first move must produce `drag-started` and `drag-moved`. All five have zero activations while held. The existing `touch-scroll` jumps straight from the press to (180, 32), takes the scroll route and finishes with zero activations.

| Scenario | End of contact | Actions committed | Width relative to rest after a 210 ms wait |
| --- | --- | ---: | ---: |
| `touch-slide` | Lift at (198, 82) | 1 | −2.35 pt |
| `touch-slide-return` | Move to (302, 82), pause, return to (162, 82), pause and lift | 1 | −2.36 pt |
| `touch-slide-exit` | Lift at (302, 82) with no separate move | 0 | −2.36 pt |
| `touch-slide-cancel` | Cancel the gesture and deliver a late lift | 0 | 0 pt |
| `touch-slide-interrupt` | Add a second finger at (208, 82) and lift both | 0 | 0 pt |

While outside the target, the paused button produced the same PNG hash as the inside hold. [Returning and lifting](final.png) changed the action counter once. Lifting outside produced both a final move and a drag end from GPUI, with a visible [compression below rest](rebound.png). Cancellation and the second finger produced `drag-cancelled` and no extra action on any subsequent lift. A final wait of 270 ms restored the button face in all five cases.

## Repeat

Run the archived checks with Python 3. Run the live suite in a logged-in Mac session with Metal and the [native inspector prerequisites](../../../../docs/agent-inspection.md#inspect-native-controls-on-macos).

```sh
python3 -m unittest scripts.test_inspect_macos.Inspection.test_command_slides
python3 scripts/inspect-macos.py suite native/command --jobs 2 --capture frames
```

The [contact sequences](../../../../reference/inspection/scenes.rs) exercise GPUI in a hidden 360 × 200 pt window on macOS 27.3.1 (26C91), Apple M2 Max, 2×, light appearance, normal contrast, transparency and motion enabled. The [frame checks](../../../../reference/inspection/main.rs) sample the counter separately from the face. Wait durations exclude event dispatch and image readback. Input and activation are simulated. This evidence covers the standalone button in that configuration. It does not establish physical touch timing, accessibility settings, visible presentation or a frame-by-frame SwiftUI match.

## First movement outside after a hold

The [follow-up run](held.json) on macOS 27.3.1 used the hidden Metal inspector with simulated contacts at 2×, standard motion, standard transparency and light appearance. Three scenarios passed 306 checks in 29 frames as part of a 108-scenario suite. All three wait 540 ms before the first move.

| Input path | Observed result |
| --- | --- |
| `native/command` · `touch-slide-hold-exit` | The first move landed 36 pt outside the face. The button stayed 108 pt wide. Release compressed the plate by 2.35 pt and committed no action. |
| `native/command` · `touch-slide-hold-return` | The same first move kept the plate raised. Returning to (162, 82) and releasing committed exactly once. |
| `native/scroll` · `touch-hold-scroll` | A scrollable ancestor took the pan. The offset reached 24 pt and then 48 pt. Only the fresh recovery tap activated the button. |

The two standalone travel frames matched the earlier [raised plate](travel.png) byte for byte. The first move in `touch-scroll` after a shorter 200 ms wait still became a pan. Compare these paths with the [recorded iPhone and iPad displacements](../../../interaction/apple-27/buttons/drag/README.md). The original 500 ms dwell and 60 pt margin still apply to vertical departures. The action still requires release inside. These tests do not establish device event timing or the exact boundaries used by SwiftUI.

The [two side paths](sides.json) passed 168 checks in 16 frames as part of the 110-scenario run. After a 200 ms wait, the first movement went from (180, 82) to (70, 82) or (290, 82), 64 pt beyond the resting face. Both travel images matched [the original raised plate](travel.png). Neither outside release fired. Both compressed by more than 2.3 pt before returning to the initial pixels. See the separate [SwiftUI study](../../../interaction/apple-27/buttons/exits/README.md) for the iPhone and iPad action difference.

Run `python3 scripts/inspect-macos.py suite native/command --capture frames` and compare `touch-slide-left` with `touch-slide-right`. On Linux ARM64 the same distance on the right initially failed a unit test because GPUI excludes the right edge there. Both targets now compare the distances from each edge directly. Only macOS provided rendered frames for this check.
