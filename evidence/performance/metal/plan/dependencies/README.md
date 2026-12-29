# Planning glass transfers for moving controls

The [planner](../../../../../patches/glass_region.rs) checks whether a lens can share a snapshot with other lenses in paint order. At eight or more lenses it first checks each pair's combined read and write bounds. Disjoint bounds rule out all three conflicts. For overlapping bounds it keeps the directional checks, including the distinction between a later read and a later write. A stack of overlapping writes can also inherit the previous lens's dependencies when that lens already waits for every earlier draw. The optimization changes no texture coordinates, copy rules or shaders.

## What the checks cover

* A Rust test compares the complete set of predecessors, including transitive edges, and permission to merge strips for **12,672 groups**. It compares filtered and exhaustive checks at all 33 group sizes from zero to 32, four drawable sizes and 96 arrangements of overlapping, dispersed, clipped and mixed glass.
* The [benchmark](bench.rs) compares the prior planner at `defe3bf649ff2751afe9a6946f5ce1f1ac922eaf` to the revised planner in one optimized executable. It requires exactly equal pass sequences, including masks, texture rectangles, blit rectangles and mip counts. Each implementation also checks its cache against fresh planning. The 39 cases run 64 positions forward and backward at 1920 × 1080, 1918 × 1078 and 3840 × 2160, covering **14,976 groups per capture**.

## CPU timings

Apple M2 Max, macOS 27.3.1 (26C91), Rust 1.101.0, December 29, 2026. Input was synthetic device-pixel motion. Each timing uses 4,096 plans at 1920 × 1080 with a new cache per round. The order rotates between the old cache, new cache and fresh revised planner. After three warmup rounds, each column reports median nanoseconds per plan over 12 rounds and the median paired percentage saving. Negative savings indicate extra time. Two exploratory runs of the earlier 12-lens cutoff coincided with heavy parallel compilation. The reported captures use the final eight-lens cutoff after that build completed. The [first](first.csv) and [repeat](repeat.csv) captures below used separate builds.

| Group and motion | First, prior → revised (ns) | Repeat, prior → revised (ns) | Paired savings |
| --- | ---: | ---: | ---: |
| 3 moving 1 px | 173.4 → 174.5 | 174.2 → 178.5 | -1.3%, -1.1% |
| 8, last moving ¼ px | 117.3 → 115.3 | 115.7 → 113.4 | 1.5%, 2.1% |
| 8 moving 1 px | 419.5 → 424.4 | 427.8 → 438.3 | -0.9%, -1.2% |
| 11, last moving ¼ px | 148.2 → 141.6 | 152.6 → 144.9 | 4.6%, 6.5% |
| 12, last moving ¼ px | 163.7 → 154.9 | 165.0 → 153.3 | 5.3%, 7.0% |
| 16, last moving ¼ px | 232.0 → 198.2 | 229.8 → 198.5 | 14.4%, 13.6% |
| 24 still | 83.0 → 82.9 | 82.5 → 84.5 | -0.1%, -1.9% |
| 24, last moving ¼ px | 397.1 → 314.0 | 394.5 → 310.6 | 20.7%, 21.9% |
| 32, last moving ¼ px | 610.3 → 452.1 | 602.7 → 440.7 | 27.1%, 27.3% |
| 24 moving ¼ px | 1195.3 → 1164.2 | 1201.9 → 1158.9 | 2.5%, 3.6% |
| 24 moving 1 px | 1495.8 → 1417.2 | 1536.2 → 1399.9 | 5.3%, 9.0% |
| 32 moving 1 px | 2172.0 → 2007.6 | 2117.8 → 1967.4 | 8.2%, 7.5% |
| 24 moving vertically | 1433.2 → 1271.9 | 1410.6 → 1228.1 | 11.7%, 12.6% |
| 24 crossing paths | 1482.9 → 1379.6 | 1514.2 → 1435.1 | 6.9%, 8.5% |
| 24 with radial sharing off | 1269.8 → 1242.3 | 1344.9 → 1267.9 | 1.2%, 5.5% |
| 24 packed, 64 px spacing | 1460.7 → 1436.7 | 1438.6 → 1480.9 | 2.5%, -1.7% |
| 24 overlapping, 1 px spacing | 1421.2 → 1218.7 | 1402.5 → 1230.1 | 14.0%, 14.0% |
| 24 mixed profiles | 1453.5 → 1576.6 | 1493.6 → 1555.8 | -8.1%, -2.8% |

**Dragging one control in a larger group gave the clearest gain.** Both trials took about 21% less planning time at 24 lenses and 27% less at 32. Moving an entire row of three or eight cost about 1% more. Dense packing gave inconsistent results. The mixed profile case took 8.1% and 2.8% more time. It combines transposed buttons, shadows, different frost levels and ordinary glass. Broad reads mean more pairs still need detailed checks. The [follow-up study](prefix/README.md) rechecks this workload after changing how the planner traverses dependencies.

This measures CPU planning in isolation. It does not measure draw time, presentation latency, physical input, Windows performance or parity with SwiftUI. The Windows D3D11 renderer shares the fresh planning path.

## Offscreen Metal validation

The [M2 Max replay](offscreen/environment.json) used the revised planner at `795f1b2a7` on macOS 27.3.1. The [41 margin cases](offscreen/margins.json), [156 circle layouts](offscreen/circles.json) and [seven upload cases](offscreen/uploads.json) produced byte-identical reports to the [earlier margin and circle study](../offscreen/) and [upload study](../../uploads/uploads.json).

All 30 [grouped draws](offscreen/batches.json) matched the [prior report](../../circles/offscreen/batches.json) after excluding GPU timings. Across those cases and the [individual regions](offscreen/regions.json), the largest error against full-frame rendering was one channel level. The [layer motion test](offscreen/travel.json) compared 1,584 ordered draws with the staged return, including light and dark backgrounds with and without shadows. Every pixel matched. The replay ran alongside other checks, so its GPU times are unsuitable for a latency comparison.

## Reproduce

Run from the repository root. Capturing new data requires the baseline commit in the local history and a new output filename.

```sh
study=evidence/performance/metal/plan/dependencies
python3 "$study/measure.py" "$study/first.csv"
python3 "$study/measure.py" "$study/repeat.csv"
tmp=$(mktemp -d)
rustc --edition=2024 --test patches/glass_region.rs -o "$tmp/tests"
"$tmp/tests"
python3 "$study/measure.py" --capture "$tmp/timings.csv"
# On a Mac with the renderer dependencies installed
./scripts/replay-metal "$tmp/offscreen"
```
