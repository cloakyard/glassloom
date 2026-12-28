# Rapid switch, checkbox and toggle button input

Two clicks before a window draws should turn an initially off control on and then off. The earlier Mac controls could request on twice. A third click could leave the correct final image with three requests for on. The controls now share the latest request across input paths until the next host render. That render resolves the value. Accepting a change keeps a newer press attached, while an unrelated edit cancels it.

## Native replays

The [recorded inputs and callbacks](replays.json) compare the public controls at `2f5551114` and `0e367da17` with the same [inspector scenarios](../../../reference/inspection/scenes.rs). The 44 rapid scenarios account for 165 checkpoints per build. Another 58 scenarios cover existing behavior. Both runs used macOS 27.3.1, an M2 Max, hidden Metal windows at 2×, Dark appearance, standard contrast, transparency and motion, and simulated GPUI input. Each run executed 5,428 checks at 637 checkpoints.

| Scene | Earlier passes | Revised passes | Checks per run |
| --- | ---: | ---: | ---: |
| Switch | 47/55 | 55/55 | 3,110 |
| Checkbox | 26/31 | 31/31 | 1,848 |
| Toggle button | 9/16 | 16/16 | 470 |

- The double and triple clicks, a second press held across the render and mixed touch and mouse input failed on all three original controls. Every revised control emitted on, off, on for the triple click.
- For the switch, a drag back to the requested side now emits no duplicate change. Reversing the drag issues the opposite request. A release without a drag remains a click even if the up coordinate moved.
- The toggle button has a 152 × 56 pt touch target. Tapping at (171, 123) after a mouse click left the [old selection on](toggle-mouse-rapid-padding-before-final.png). The [new selection returns to off](toggle-mouse-rapid-padding-after-final.png). The reverse input order passes too.
- For both Space and mouse rejection the host ignores the first request without notifying. After a rendered checkpoint, the retry requests on again. This measures recovery across a render. The inspector itself draws each checkpoint, so a silent host waking on its own is unverified.

## SwiftUI comparison

On the same Mac, [application-local event replay](swiftui-switch.json) compared the public switch with SwiftUI in Light and Dark. Both reported seven changes over 36 phases in each appearance. Across four motions in each appearance the mean absolute thumb center error ranged from 0.542 to 1.000 pt. Rim span error ranged from 0.278 to 0.403 pt. The [interruption run](swiftui-release.json) matched all six release outcomes per appearance with the finish-drag-when-disabled option enabled. The rapid bursts use the Boolean callback contract. They have no frame-matched SwiftUI reference. Repeated Space uses discrete presses. Hardware keyboard repeat, physical touch and rapid assistive activation remain unverified.

## Repeat

Run these commands from the repository root. The first only reads archived evidence. The next group requires the macOS development environment. The two switch comparisons open windows.

```sh
python3 -m unittest scripts.test_inspect_macos.Inspection.test_queued_toggles
mkdir -p target
for control in soundings check toggle
do
  python3 scripts/inspect-macos.py suite "native/$control" --capture frames --jobs 3 > "target/$control.json"
done
python3 scripts/inspect-macos.py query native/toggle --report target/toggle.json \
  --scenario mouse-rapid-padding --timeline --at 171,123
scripts/compare-switch
scripts/compare-switch --lifecycle
```
