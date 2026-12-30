# Inspect native controls without a running app

## Trace a slider drag

The [saved touch replay](slider.json) contains 14 checkpoints from a hidden Metal window on an Apple M2 Max running macOS 27.3.1. It used simulated touch contacts and activation. The slider reaches 100, cancels back to 50 and commits 25 on a second drag.

From the repository root, run this on any machine with Python 3.11 or later.

```sh
python3 scripts/inspect-macos.py query --report evidence/macos/inspection/tree/slider.json --stage press --at 180,100
```

At this point both stacks contain hitboxes `[2, 1, 0]` in front-to-back order. Hitbox 2 belongs to node 6. Follow its parents to find the `GlassSlider` at node 4. The empty `areaIndices` means no painted lens or named probe covers this point. Use the callback counts and values to check what the drag actually did.

## Check what a glass panel blocks

In this [scroll replay](scroll.json), a fixed Regular glass panel sits above the moving Soundings button. The 360 × 200 pt window ran on macOS 27.3.1, Apple M2 Max, Metal at 2×, in dark appearance. GPUI received scripted mouse and wheel events with normal motion and transparency.

| Initial | Covered press | Exposed | Exposed press |
| --- | --- | --- | --- |
| ![Button below fixed panel](initial.png) | ![Button seen through the fixed panel](covered-press.png) | ![Button below panel again](exposed.png) | ![Visible press feedback](press.png) |

```sh
python3 scripts/inspect-macos.py query --report evidence/macos/inspection/tree/scroll.json --stage covered-press --at 180,48
python3 scripts/inspect-macos.py query --report evidence/macos/inspection/tree/scroll.json --stage press --at 180,102
```

1. A wheel delta of −102 centers Soundings behind the panel. At (180, 48) the native mouse stack is `[3]` and the scroll stack is `[3, 2, 1, 0]`. The panel’s `BlockMouseExceptScroll` hitbox stops the click. The covered press and release leave the pixels unchanged and the callback count at zero.
2. A wheel delta of +54 at that same point moves the viewport back to a 48 pt offset. At the exposed button’s center both queried stacks contain `[2, 1, 0]`. Pressing changes the button pixels and releasing fires one callback. Another +48 restores the original frame exactly.
3. Compare the signed wheel deltas in `point.samples[].events[].args` with the resulting offsets in `point.samples[].value`. Older replays without a recorded wheel position omit these events from point results.

To capture all ten stages on a Mac, run `python3 scripts/inspect-macos.py run native/scroll --scenario wheel-return --tree --capture frames`. The [offline tests](../../../../scripts/test_inspect_macos.py) compare the four saved images with the replay’s hashes. This verifies how the rectangular blocker in the [scroll fixture](../../../../reference/inspection/scroll.rs) affects the button. It leaves rounded corner routing and physical trackpad input open.

## Check one edge of a tab

The [covered tab replay](covered-tab.json) retains one scenario from the earlier 447-case suite below, with its own 94 checks. The hidden Metal window ran in Light appearance at 2× on macOS 27.3.1, Apple M2 Max, with scripted mouse input. The fixture places an overlay across the last tab and part of its neighbor.

```sh
tabs=evidence/macos/inspection/tree/covered-tab.json
python3 scripts/inspect-macos.py verify --report "$tabs" --stage cover --target GlassTabView --at 180,178
python3 scripts/inspect-macos.py verify --report "$tabs" --stage cover --hitbox 2 --edges
python3 scripts/inspect-macos.py verify --report "$tabs" --stage uncover --hitbox 2 --edges
```

The first check locates the middle tab at (180, 178). Read `targetHitboxes` to find hitbox 2 and its owner, node 20. It spans x = 123–237 pt and y = 162–194 pt. Hitbox 6 starts at x = 228 pt. The center passes. The second command exits 1 because the right sample at (235, 178) hits only the overlay. Both mouse and wheel stacks stop at hitbox 6. In the third check the overlay is gone and all five samples pass.

The [catalog check](edges.json) compares the targeted and ordinary offline stacks across all 17,893 hitboxes from that suite. From a complete saved report, run `python3 evidence/macos/inspection/tree/summarize.py --edges target/trees.json`. Recreate the report with the [catalog commands](#reproduce-the-catalog) or use `--capture failure`.

| Result | Recorded count |
| --- | ---: |
| Hitboxes with empty bounds, counted once per anchor | 90 |
| Samples outside the viewport during relocation | 6 |
| In-window samples with the requested hitbox in the mouse stack | 88,857 |
| In-window samples blocked by menus, a fixed glass panel or tab overlays | 152 |

All 89,009 in-window samples agreed with the ordinary point queries for both mouse and wheel routing. The native reference checks one position per checkpoint. The additional samples replay the recorded rectangles offline. They cannot establish physical pointer routing, click listener behavior or display latency. The [regression tests](../../../../scripts/test_inspect_macos.py) also cover a clipped edge, different blockers for mouse and wheel, an unowned hitbox and ambiguous targets.

## Compare the same gesture

Two hidden Metal runs on December 29, 2026 passed all 32,668 checks each. The runs used the first startup change and the revised reserve check on the same M2 Max, in Light appearance at 2×. Each replay used `python3 scripts/inspect-macos.py suite --jobs 3 --capture failure --tree`.

The [full comparison](comparison.json) covered 447 scenarios in 16 scenes, 3,432 checkpoints, 64,960 element records and 17,893 hitboxes per run. Ten checkpoints had a single node whose bounds differed by 0.5 pt, one backing pixel. Four were in Range and six in Studio. No focus, clip, parent, hitbox or native probe changed. A frame can move as its spring advances between scheduled samples. The two runs alone cannot attribute these shifts to the scheduler.

The [earlier](range-before.json) and [later](range-after.json) one-case extracts retain the original build, settings and every checkpoint from the same range gesture. Each extract contains just this case with its own check totals. The [offline command](../../../../docs/agent-inspection.md#compare-native-component-trees-offline) should report four changed checkpoints and exit 1. Each change moves both horizontal edges of node 7 by 0.5 pt. No image file is required.

## Reproduce the catalog

On a Mac, [prepare the native inspector](../../../../docs/agent-inspection.md#run-a-native-suite), then run the following commands.

```sh
mkdir -p target
python3 scripts/inspect-macos.py suite --tree --capture never > target/trees.json
python3 evidence/macos/inspection/tree/summarize.py target/trees.json
```

The [summary by scene](summary.json) covers all 447 scenarios across 16 scenes on December 29, 2026. All 32,668 scenario assertions passed. At each of 3,432 checkpoints the [verifier](summarize.py) checked one root, parent order, geometry, focus and hitbox references. The recorded trees contained 64,960 element instances and 17,893 hitboxes. A single node held focus at 2,084 checkpoints.

The [native patch](../../../../reference/inspection/tree.patch) calls GPUI’s hit test at the center of the last nonempty clipped hitbox, or at the origin when none exists. The [offline query](../../../../scripts/inspect-macos.py) reproduced both ordered stacks at every sampled position. This checks one position per checkpoint. All 43 samples in the four scroll scenarios produced distinct mouse and scroll stacks. The verifier rejects a catalog with no such sample. [Synthetic tests](../../../../scripts/test_inspect_macos.py) also cover clipping and independent blockers. The inspector forces a redraw, so cached subtree reuse remains untested. A geometric match alone cannot establish event delivery, accessibility focus or display latency. Check the input and callbacks for each scenario.
