# Who owns a tab drag?

A finger drags from Today to Notes. While it is still down, the mouse clicks Map. The same tab row used to publish Map and drop the finger's later lift. In both flat and grouped bars, the first device now keeps the drag until lift or cancellation.

| Grouped bar before the fix | After the same input |
| --- | --- |
| ![Map selected by a competing mouse click](before.png) | ![Notes selected by the original contact](after.png) |

## What changed

The [shared bar](../../../../crates/glassloom/src/navigation/lens.rs) handles three interruptions.

- A new left press anywhere cancels an unfinished mouse drag during event capture. The new target still gets its press.
- A second input device cannot take over the lens. A touch on a tab during a mouse drag is consumed so that GPUI cannot turn it into another click.
- Each lift checks the visible hitbox. The mouse retains the outside border and direct touch retains the inset face.

The [replay](replays.json) used macOS 27.3.1 on M2 Max with a hidden 360 × 200 pt Metal window at 2× in Light appearance. Activation, direct contacts and mouse events came from the inspector. Reduce Motion, Reduce Transparency and Increase Contrast were off. The baseline used the bar from `3ebeda647` with the same new scenarios.

| Scenario | Input | Unwanted selections before → after, both layouts |
| --- | --- | ---: |
| `restart-outside` | Lose mouse-up, press in the page, release over Notes before another paint | 2 → 0 |
| `touch-owner` | Direct drag, then a mouse click on Map | 2 → 0 |
| `mouse-owner` | Mouse drag, then a direct tap on Map | 2 → 0 |
| `touch-covered` | A panel covers Notes before a direct lift | 2 → 0 |
| `mouse-covered` | A panel covers Notes before a mouse release | 0 → 0 |

![Today stays selected when a panel covers Notes before the finger lifts](covered.png)

The inspector checks the panel color at the release point before lift, on lift and after removal. Each scenario keeps Today visible until the owner lifts over an exposed tab or retries. All ten finished on Notes with exactly one change, including all six retries. They passed 774 checks across 94 frames. The tab suite improved from 16 to 24 passing scenarios out of 24. The 14 existing scenarios retained identical final PNGs. Across all eleven scenes, the suite passed 9,206 checks over 958 frames in 121 scenarios.

A separate [Rust motion replay](../../../interaction/convergence/desktop/README.md) retained the archived bounds for 2,711 observations over 248 gestures. Those inputs came from SwiftUI on the iPhone and iPad simulators running 27.3. They check that the new input guards leave the trajectory of an ordinary press and drag intact.

## Repeat

Use a [prepared Mac checkout](../../../../docs/agent-inspection.md#inspect-native-controls-on-macos). Each scene runs all its scenarios. Compare `value`, `changes`, `regions.panel` and, where present, `covered` at the interruption and final frames. The Python test checks the archived results and image digests without opening a window.

```sh
python3 scripts/inspect-macos.py suite native/tabs --capture frames
python3 scripts/inspect-macos.py suite native/views --capture frames
python3 scripts/test_inspect_macos.py Inspection.test_tab_ownership
python3 evidence/interaction/convergence/desktop/replay.py > target/tab-bounds.json
diff -u evidence/interaction/convergence/desktop/bounds.json target/tab-bounds.json
```

This measures input routing and rendered app pixels. Physical multitouch, trackpad switching, visible display timing, other platforms and agreement with SwiftUI during these interruptions remain open.
