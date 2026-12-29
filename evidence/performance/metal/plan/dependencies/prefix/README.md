# Avoiding repeated checks of earlier glass draws

The [previous study](../README.md) found a 2.8–8.1% planning regression in a 24-lens group mixing shadows, transposed buttons, frost levels and ordinary glass. The revised [scheduler](../../../../../../patches/glass_region.rs) checks earlier draws in reverse. When a lens must wait for a draw that already waits for all of its predecessors, those earlier dependencies follow automatically. This shortcut only applies after a merge barrier has been found. Otherwise a skipped pair could incorrectly permit a shared snapshot. The pass builder now walks only the set bits naming unissued draws, still in ascending paint order.

## Exact checks

* All 24 standalone Rust tests passed in debug and optimized builds. A targeted case keeps strip sharing for earlier reads of later writes, catches an earlier barrier behind those reads and verifies that an unrelated intermediate draw remains independent.
* The [mixed profile check](check.rs) matched **67,584 groups** against `defe3bf649ff2751afe9a6946f5ce1f1ac922eaf`. It covers all 33 group sizes, 16 seeded arrangements each, four drawable sizes and 32 steps of fractional travel in both directions. It includes joined, clipped, standard, circular, shadowed and transposed profiles.
* Each [timing run](../bench.rs) separately checked 14,976 groups on the same baseline. Both checks require exact agreement on pass order, member masks, copy and transfer rectangles and mip counts. Both implementations must also agree with their own uncached plans.

## Metal replay

The [offscreen replay](metal.json) on M2 Max reproduced the [previous Metal comparison](../README.md#offscreen-metal-validation) across 41 margin cases, 156 circle layouts, seven upload cases, 30 regions, 30 batches and 1,584 ordered layer draws. The renderer was built with changes in the working tree. The recorded revision names the checkout at capture time. The planner installed into GPUI matched the source in `6cfd20daf` byte for byte. The report records its SHA-256 digest.

To repeat, run `./scripts/replay-metal target/metal-current` on a Mac and compare each named JSON file with [the earlier data](../offscreen/). Exclude `gpu_ms` from each batch. The recorded checksums use Python's `json.dumps(report, sort_keys=True, separators=(',', ':'))` encoded as UTF-8. The replay validates rendering and draw order. Concurrent builds make these GPU timings unsuitable for performance comparisons.

## Planning time

On Apple M2 Max, macOS 27.3.1 (26C91), December 29, 2026, Rust 1.101.0, optimized with `rustc -O`. The input was synthetic geometry. The table shows median paired reductions in planning time against `defe3bf64`, using the [same workload and timing method](../README.md#cpu-timings) in three independent builds. Each capture records 12 rounds per case, 4,096 plans per round, rotating through old cache, revised cache and fresh revised planning. Negative values indicate additional time.

| Group and motion | [First](first.csv) | [Repeat](repeat.csv) | [Third](third.csv) |
| --- | ---: | ---: | ---: |
| 24 mixed profiles | 16.4% | 16.6% | 16.5% |
| 24 packed, 64 px spacing | 9.7% | 9.2% | 9.1% |
| 24 overlapping, 1 px spacing | 14.7% | 14.3% | 14.7% |
| 24 crossing paths | 8.6% | 9.3% | 8.8% |
| 24 with radial sharing off | 6.1% | 3.1% | 8.6% |
| 24, last moving ¼ px | 27.5% | 30.5% | 22.6% |
| 32, last moving ¼ px | 28.0% | 27.1% | 28.5% |
| 24 moving ¼ px | -1.6% | 3.9% | 3.9% |
| 24 moving 1 px | 7.6% | 6.3% | 6.7% |
| 32 moving 1 px | 15.0% | 8.7% | 10.7% |
| 3 moving 1 px | 1.5% | -2.3% | -2.1% |
| 8, last moving ¼ px | 3.6% | -4.1% | 3.3% |
| 8 moving 1 px | 2.9% | 21.2% | 1.7% |
| 12 moving 1 px | -23.4% | 1.9% | 1.1% |
| 16 moving 1 px | -6.3% | 1.5% | 2.4% |

**Mixed profiles were faster in all 36 paired rounds.** Median planning time in the third run fell from 1,427.6 ns to 1,195.9 ns per mixed group. In that same run, moving one lens took 405.0 → 313.6 ns for 24 lenses and 607.8 → 433.9 ns for 32. All comparisons use the same original baseline as the previous study. The savings do not add to the earlier percentages.

The first two runs overlapped other validation work on the Mac. The 12-lens whole-pixel case in the first run was 23.4% slower, while both later runs were slightly faster. The 8-lens result also varied considerably. Three moving lenses took about 2% longer in two runs. Treat small groups as inconclusive and avoid projecting the larger-group gains onto them.

These CPU measurements exclude rendering and presentation. They do not establish Windows performance or parity with SwiftUI.

## Reproduce

Run from the repository root with the baseline revision in local history. A new timing file requires a new output path.

```sh
study=evidence/performance/metal/plan/dependencies
for run in first repeat third; do
    python3 "$study/measure.py" "$study/prefix/$run.csv"
done
tmp=$(mktemp -d)
mkdir "$tmp/before" "$tmp/after"
for file in glass_region.rs glass_sampling.rs; do
    git show "defe3bf649ff2751afe9a6946f5ce1f1ac922eaf:patches/$file" > "$tmp/before/$file"
    cp "patches/$file" "$tmp/after/"
done
cp "$study/prefix/check.rs" "$tmp/"
rustc --edition=2024 -O "$tmp/check.rs" -o "$tmp/check"
"$tmp/check"
python3 "$study/measure.py" --capture "$tmp/timing.csv"
```
