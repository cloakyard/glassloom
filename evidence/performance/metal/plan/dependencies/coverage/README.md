# Reusing a transfer plan during isolated motion

The [planner](../../../../../../patches/glass_region.rs) can now reuse a group’s transfer plan when a single lens changes only its raster coverage. It compares the resolved geometry with the write rectangle replaced. All other fields must match. The rectangle covering the previous and new writes must also miss every other read and write. Any conflict, second changed lens or changed sampling bound takes the full scheduling path. The renderer still draws the new position against the current frame. Keeping the footprint calculations inline also helped when multiple lenses moved in the optimized Rust benchmark.

## Verification

The reference is `011afca60e8a57327597e9b866ecc604f69de728`. The [isolated motion check](check.rs) matched **405,504 groups**. Every position in groups of 1 through 32 moved individually in 128 quarter-pixel steps forward and back. The check used circular profiles at 1920 × 1080 and 1918 × 1078 and disabled circular sharing at 640 × 480. It compared old and revised caches with their respective fresh plans and required the same sequence of masks, mip counts, texture and blit rectangles. Each [benchmark](../bench.rs) run also checked 14,976 groups. The Rust regression test checks actual reuse, invalidation at a transfer boundary and a one-pixel crossing into a neighbor’s read in both directions.

The [offscreen Metal replay](../../../../../../scripts/replay-metal) on the M2 Max at `d0b661fec` matched all 1,584 ordered draws across two appearances and three foregrounds. The parsed [reference results](../offscreen/) for margins, circles, uploads, regions, batches and travel were unchanged after excluding the per-run GPU timings in the batch report. This checks the rendered output separately from planning time.

## CPU time

Apple M2 Max, macOS 27.3.1 (26C91), December 29, 2026, Rust 1.101.0, synthetic input. The [timing method](../README.md#cpu-timings) rotates the old cache, new cache and fresh revised planner. Each column shows median paired reductions for 12 rounds of 4,096 plans at 1920 × 1080. Negative numbers indicate extra time.

| Motion | [First](first.csv) | [Repeat](repeat.csv) |
| --- | ---: | ---: |
| Last of 3, ¼ px | 27.5% | 27.5% |
| Last of 8, ¼ px | 34.9% | 34.0% |
| Last of 16, ¼ px | 41.8% | 41.7% |
| Last of 24, ¼ px | 47.3% | 48.0% |
| Last of 32, ¼ px | 51.1% | 51.3% |
| All 8, ¼ px | 9.5% | 10.3% |
| All 24, ¼ px | 8.3% | 7.8% |
| All 24, 1 px | -1.8% | 6.9% |
| Mixed profiles, 24 | 9.0% | 6.7% |
| Stationary, 8 | -3.7% | -3.9% |
| Alternating 32 and 8 | -17.4% | 1.0% |

In the repeat, moving one of 24 lenses took 315.7 → 163.7 ns per plan. Stationary groups of eight took 32.0 → 32.3 ns. The alternating case varied substantially between runs, so its cost remains uncertain. These results measure CPU planning in isolation. They do not establish presentation, Windows or SwiftUI performance.

## Reproduce

From the repository root with the reference commit available locally, run the following. The new capture uses the same benchmark driver with this study’s baseline.

```sh
cd evidence/performance/metal/plan/dependencies
python3 measure.py coverage/first.csv
python3 measure.py coverage/repeat.csv
tmp=$(mktemp -d)
mkdir "$tmp/before" "$tmp/after"
base=011afca60e8a57327597e9b866ecc604f69de728
for file in glass_region.rs glass_sampling.rs; do
    git show "${base}:patches/$file" > "$tmp/before/$file"
    cp "../../../../../patches/$file" "$tmp/after/"
done
cp coverage/check.rs "$tmp/"
rustc --edition=2024 -O "$tmp/check.rs" -o "$tmp/check"
"$tmp/check"
python3 -B -c 'import measure, sys; from pathlib import Path; measure.BEFORE=sys.argv[1]; measure.capture(Path(sys.argv[2]))' "$base" "$tmp/capture.csv"
python3 measure.py "$tmp/capture.csv"
```
