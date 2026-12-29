# Moving the first lens in a glass group

A toolbar may contain a moving button followed by fixed controls. The [previous planner](../README.md) discarded an entire cached plan when the first lens changed after a batch size switch. The [revised planner](../../../../../../../patches/glass_region.rs) checks the next lens. If it stayed fixed, the first lens receives the same geometry and dependency checks as an isolated change elsewhere in the group. If both changed, the planner rebuilds the group. Every remaining input is still checked or recomputed in both paths.

Switching slots now exchanges pointers. On this arm64 build the renderer moves 56 bytes during a cache handoff, down from 128. The first multi-lens group now incurs an additional 80-byte heap allocation for its record. The second slot still allocates only on a size change. Empty and single-lens requests leave both slots untouched.

## Planning time

The [paired study](measure.py) compares commit `785ffaced` with `5ef7af980` on an Apple M2 Max running macOS 27.3.1 (26C91), December 29, 2026. Both captures used Rust 1.101.0 in optimized mode, synthetic geometry and stopped VMs and simulators. Each number shows the median paired reduction in CPU planning time across 12 rounds. Negative values mean a slowdown. These measurements cover the renderer's cache handoff, geometry and scheduling. Windows performance, GPU frame time and input-to-display latency require separate tests.

| Alternating sizes | Motion | [First](first/groups.csv) | [Repeat](repeat/groups.csv) |
| --- | --- | ---: | ---: |
| 3 + 8 | First lens | 68.5% | 68.5% |
| 8 + 24 | First lens | 79.4% | 79.4% |
| 8 + 32 | First lens | 80.7% | 81.0% |
| 24 + 32 | First lens | 82.2% | 82.2% |
| 3 + 8 | Middle lens | 9.1% | 8.2% |
| 3 + 8 | Resize | 5.9% | 5.8% |
| 8 + 24 | Resize | 3.3% | 3.4% |
| 8 + 32 | Resize | 3.1% | 2.5% |
| 24 + 32 | Resize | 1.4% | 0.7% |
| 3 + 8 | Whole group | −1.2% | −1.2% |
| 8 + 32 | Whole group | −0.2% | −1.5% |
| 8 + 8 | Whole group | 5.3% | 5.9% |

The [alternating groups benchmark](../batches.rs) moves one lens by ¼ px per frame or all lenses by 1 px. Resizing alternates 1920 × 1080 and 1918 × 1078. Each round starts cold and runs 3,072 visits. For a moving first lens, all 24 paired rounds per distinct size pair favored the new planner. In the repeat the 24 + 32 case fell from 1,100.5 to 193.7 ns per visit. Moving the entire group in two distinct sizes ranged from 1.5% slower to 0.2% faster.

The [broader benchmark](../../bench.rs) rotates through both caches and fresh planning over 4,096 calls per round. In the [first](first/motion.csv) and [repeat](repeat/motion.csv) runs, 24 moving controls with mixed optical profiles used 3.9% and 1.4% less planning time. Moving only the last lens of 32 was 2.5% slower in the first run and 1.0% faster in the repeat.

## Correctness

All 27 standalone tests passed in debug and optimized builds. The added regression test covers a two-lens group with no remaining inputs, a changed first and last lens with a stationary second lens, and simultaneous changes to the first two lenses. It checks both the actual cache state and scheduling decisions.

Each run matched **494,304 group visits** across both revisions and their fresh plans. The [mixed layout check](../../prefix/check.rs) covers 67,584 visits, the [isolated lens check](../../coverage/check.rs) covers 405,504 and the two timed studies validate 6,240 and 14,976 visits before measuring. The comparisons require identical pass order, masks, mip counts, texture regions and blit rectangles.

The [offscreen Metal replay](metal.json) matched all 1,584 ordered draws in two appearances with three symbols. The [comparison](replay.py) checked the installed planner against the source and matched the [earlier reports](../../offscreen/) for 41 margin cases, 156 circle layouts, seven uploads, 30 regions, 30 batches and both travel reports. Only per-run GPU times were excluded from the batch comparison. The shader and binding digest matched the previous run. This replay generated the header with GPUI's own binding function and the locked cbindgen version, then invoked the same Metal replay driver directly.

## Reproduce

Run from the project root with the baseline commit available locally. The capture command requires a new output directory. The final two commands require the Mac toolchain and Metal.

```sh
study=evidence/performance/metal/plan/dependencies/groups/lead
python3 "$study/measure.py" "$study/first"
python3 "$study/measure.py" "$study/repeat"
tmp=$(mktemp -d)
python3 "$study/measure.py" --capture "$tmp/new"
./scripts/replay-metal "$tmp/offscreen"
python3 "$study/replay.py" "$tmp/offscreen"
```
