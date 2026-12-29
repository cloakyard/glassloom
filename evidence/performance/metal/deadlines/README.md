# Metal presentation deadlines

**Prioritize when frames enter the presentation queue.** The delay from GPU completion to display alone exceeded the requested interval on 10,192 of 10,560 measured updates. No GPU execution took a full interval. Even subtracting execution time while holding all other stages fixed would leave 10,559 misses. This arithmetic isolates where time went. Changing GPU work can also change queue timing, so it cannot predict the gain from an optimization.

## What the clocks show

The [diagnostic](../../../../scripts/metal_deadlines.py) replays 88 archived windows from December 28–29, 2026 on an Apple M2 Max, macOS 27.3.1 (26C91), driver 363.5.5. The built-in 120 Hz display ran at 3456 × 2234, 2×, Aqua, standard contrast and transparency. The 3840 × 2160 drawable exceeded the panel width. The [matrix](../../../interaction/refresh/metal/README.md) and [scheduler comparison](../receipts/README.md) used GPUI animation without pointer or wheel input. The [fixed drawable comparison](../fixed-depth/README.md) used scripted wheel events. These are different workloads and builds. No new hardware trials, physical input or SwiftUI comparisons are included.

Each window had 24 warmup updates, 120 measured updates and one idle second. Three warmups failed to appear. All measured updates appeared and all exceeded their budget. No window submitted idle work. The table separates misses by whether each part of the same update exceeded 1000 / requested Hz milliseconds before rounding. The first part runs from the handler to GPU completion and the second from completion to display. No update exceeded the interval in the first part alone.

| Study | Measured | Only second part exceeded | Both exceeded | Only sum exceeded | Drawable wait exceeded |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Animation matrix](matrix.json) | 3,840 | 3,742 | 98 | 0 | 2 |
| [Scheduler comparison](receipts.json) | 2,880 | 2,399 | 362 | 119 | 42 |
| [Fixed drawable comparison](fixed-depth.json) | 3,840 | 2,890 | 701 | 249 | 121 |
| Total | 10,560 | 9,031 | 1,161 | 368 | 165 |

The final column is a subset of the first part. All 165 such waits occurred at 120 Hz. The [probe](../../../../reference/FrameTrace.m) records timestamps for each drawable. For each update we choose the earliest positive presentation timestamp. Missing callbacks invalidate the replay. A successful replacement for a skipped draw counts separately from another presentation of the same position.

With `--windows`, each p95 breakdown comes from the single update at the nearest rank. For example, [step 37 in one 120 Hz window](../receipts/forward-1920-independent-120-after.json) took 48.980 ms. Waiting for a drawable took 7.362 ms, other work through encode took 0.891 ms, the interval to GPU start took 0.611 ms, execution took 0.675 ms and presentation after GPU completion took 39.442 ms. Values round independently. The clocks do not identify which layer delayed presentation.

## Where the extra animation draws occurred

All 75 measured extra draws in the 60 Hz matrix appeared at steps 25–31. In the revised scheduler's six 60 Hz windows all 33 repeats occurred at steps 23–31, including four during warmup. The first draw appeared each time, with the scheduler requesting confirmation only on the repeat. At 120 Hz neither animation study repeated a position.

The [benchmark](../../../../src/frame_study.rs) starts updates after a 450 ms timer. The [startup policy](../../../../patches/gpui-0.2.2-metal-startup.patch) can repeat the scene for one second after opening a window without input. The [animation policy](../../../../patches/gpui-0.2.2-metal-animation.patch) reserves the last 100 ms for retries. The timing is consistent with this reserve. Capture the exact window opening time and scheduler decision per tick, then test lost callbacks before changing the retry policy. The end-to-end target remains open.

## Reproduce from the repository root

Each replay verifies the original study and checks its scores against the archived results before computing the breakdown. Groups identify build, requested rate and drawable limit.

```sh
d=evidence/performance/metal/deadlines
python3 scripts/metal_deadlines.py matrix evidence/interaction/refresh/metal --check-recorded "$d/matrix.json"
for study in receipts fixed-depth; do
  python3 scripts/metal_deadlines.py "$study" "evidence/performance/metal/$study" --check-recorded "$d/$study.json"
done
python3 scripts/metal_deadlines.py receipts evidence/performance/metal/receipts --windows
python3 -m unittest discover -s scripts -p test_metal_deadlines.py
```
