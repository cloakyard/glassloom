# Inspect a slider without a running app

The [saved touch replay](slider.json) contains 14 checkpoints from a hidden Metal window on an Apple M2 Max running macOS 27.3.1. It used simulated touch contacts and activation. The slider reaches 100, cancels back to 50 and commits 25 on a second drag.

From the repository root, run this on any machine with Python 3.11 or later.

```sh
python3 scripts/inspect-macos.py query --report evidence/macos/inspection/tree/slider.json --stage press --at 180,100
```

At this point both stacks contain hitboxes `[2, 1, 0]` in front-to-back order. Hitbox 2 belongs to node 6. Follow its parents to find the `GlassSlider` at node 4. The empty `areaIndices` means no painted lens or named probe covers this point. Use the callback counts and values to check what the drag actually did.

## Reproduce the catalog

On a Mac, [prepare the native inspector](../../../../docs/agent-inspection.md#run-a-native-suite), then run the following commands.

```sh
mkdir -p target
python3 scripts/inspect-macos.py suite --tree --capture never > target/trees.json
python3 evidence/macos/inspection/tree/summarize.py target/trees.json
```

The [summary by scene](summary.json) covers all 447 scenarios across 16 scenes on December 29, 2026. All 32,605 scenario assertions passed. At each of 3,426 checkpoints the [verifier](summarize.py) checked one root, parent order, geometry, focus and hitbox references. The recorded trees contained 64,816 element instances and 17,832 hitboxes. A single node held focus at 2,084 checkpoints.

The [native patch](../../../../reference/inspection/tree.patch) calls GPUI’s hit test at the center of the last nonempty clipped hitbox, or at the origin when none exists. The [offline query](../../../../scripts/inspect-macos.py) reproduced both ordered stacks at every sampled position. This checks one position per checkpoint. No native sample produced different mouse and scroll stacks. [Synthetic tests](../../../../scripts/test_inspect_macos.py) cover that case. The inspector forces a redraw, so cached subtree reuse remains untested. These replays do not establish event delivery, accessibility focus or display latency.
