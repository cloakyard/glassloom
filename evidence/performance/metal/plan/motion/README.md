# Planning glass while every lens moves

The [previous planner](../README.md) saved work for stationary groups but took 4.5% longer than a fresh plan when 24 lenses moved together in quarter-pixel steps. In two new runs the [updated planner](../../../../../patches/glass_region.rs) took **51.9% less CPU time than the previous cache** for that movement. It also took **21.2% and 22.6% less than a fresh plan** in the same executable. These are CPU timings for planning the transfers. They exclude drawing and presentation.

## What changed

The Metal renderer keeps a group’s resolved geometry in paint order. The planner now reads those entries in place. It updates each changed lens and rebuilds the dependency graph only when a transfer rectangle, sampled region, write region, mip count or circular optimization changes. An input can move fractionally while all of those quantities stay fixed. A rebuild still considers dependencies in both directions. The renderer always uploads the new lens geometry and samples the current background. A single control still takes its own direct path.

The standalone planner owns its temporary geometry and shares the same grouping code. Windows uses that path for D3D11. This study measured Apple M2 Max on macOS 27.3.1 (26C91), December 29, 2026. It provides no Windows timing measurement.

## CPU comparison

[First capture](first.csv) and [independent repeat](repeat.csv) used Rust 1.101.0, edition 2024, optimized with `rustc -O`. The [benchmark](bench.rs) compiled the implementation at `b1a0616ad` and the revised implementation at `9554ff2da` into one executable. Each round rotated the previous cache, revised cache and fresh revised planner through the three timing slots. The first three rounds warmed up the process. Each recorded round used 4,096 plans at 1920 × 1080, including a cold start and the renderer’s cache handoff. The table gives the medians in nanoseconds per plan and the median of the 12 paired percentage savings in each capture.

| 24 lenses | Previous → revised, first | Previous → revised, repeat | CPU saving vs previous |
| --- | ---: | ---: | ---: |
| Stationary | 82.1 → 79.0 | 82.3 → 80.6 | 3.2%, 4.7% |
| Last lens only, ¼ px | 1,117.1 → 374.3 | 1,107.9 → 369.1 | 66.7%, 66.7% |
| All moving horizontally, ¼ px | 2,087.9 → 995.2 | 2,036.1 → 973.2 | 51.9%, 51.9% |
| All moving horizontally, 1 px | 2,042.0 → 1,204.7 | 2,058.4 → 1,263.5 | 40.9%, 39.0% |

An earlier version visited the resolved entries even when every lens was stationary. That added 16–20 ns per 24-lens group. Filtering changed inputs first removed that penalty in the final pair of runs. For three and eight stationary lenses, differences were about a nanosecond. The single-lens branch was unchanged, so differences in that control do not establish a gain. When all 24 lenses moved one whole pixel, the revised cache was close to a fresh plan, 2.6% faster in one run and 1.2% slower in the other.

Before timing, each capture verified **8,448 input groups**. The 22 cases each used 64 positions forward and backward at 1920 × 1080, 1918 × 1078 and 3840 × 2160. Each cached plan matched its own fresh plan and both versions agreed on draw masks, mip levels, copy and blit rectangles. The cases include crossing paths, diagonal travel, circles with radial sharing disabled and alternating groups of 32 and eight.

## Metal validation

The [offscreen replay](offscreen/results.json) checked 41 margin cases, 156 circular layouts and 192 moving-photo pairs. The margin and circle records matched the [previous radial fixtures](../../radial/offscreen/) byte for byte. Comparisons at identical sampling coordinates had zero maximum RGB error. Separate full-texture grid comparisons reached a maximum difference of one channel level out of 255. The GPU timings in the offscreen archive compare trimmed and full transfers within one build.

The [travel fixture](../../../../../src/frame_study.rs) moved 24 independent circular faces and their labels right by one device pixel per step while a photo moved two pixels left. Local AppKit wheel events drove focused windows on the 3456 × 2234 built-in display at 2×, up to 120 Hz, in Aqua with standard contrast and transparency. The 4K drawable extended past the physical panel. Both probes used the same three-drawable policy, shader and fixture. Each trial ran both launch orders at 60 and 120 Hz with 1080p and 4K drawables.

The [first 16 windows](live/results.json) and [repeat](repeat/results.json) displayed all 768 warmup positions and all 3,840 measured positions in order, with zero idle submissions. Every step and retry used the expected transfer schedule for its phase in a 16-step cycle. Both builds planned 400 copies per 120 positions, covering 59,148,864 pixels at 1080p and 52,576,768 at 4K.

Each row gives the median of four window measurements per build across both sizes and orders. The p95 interval runs from enqueue to the first Metal presentation of each measured position. The post-GPU interval runs from GPU completion to presentation. Each percentile is measured independently.

| Trial | Requested rate | Enqueue to presentation p95, ms | Post-GPU p95, ms | Positions/s |
| --- | ---: | ---: | ---: | ---: |
| First | 60 Hz | 27.88 → 27.92 | 24.87 → 24.80 | 60.13 → 60.00 |
| Repeat | 60 Hz | 28.92 → 28.68 | 24.82 → 24.81 | 60.13 → 60.13 |
| First | 120 Hz | 40.49 → 44.96 | 31.11 → 34.82 | 117.54 → 116.11 |
| Repeat | 120 Hz | 44.14 → 42.40 | 33.41 → 31.26 | 114.72 → 118.02 |

**Presentation did not improve consistently.** At 120 Hz the two trials disagree on both p95 and throughput. At 60 Hz the differences in median p95 were below 0.25 ms. None of the 32 windows met the end-to-end budget. Post-GPU p95 alone exceeded a refresh period in each group. Further work should isolate the display queue and check physical input on a second display. These timings do not measure scanout or establish parity with SwiftUI.

## Reproduce

Regrade the saved captures from the repository root. The CPU capture additionally needs Rust and the previous revision in the local Git history.

```sh
plan=evidence/performance/metal/plan/motion
python3 "$plan/measure.py" "$plan/first.csv"
python3 "$plan/measure.py" "$plan/repeat.csv"
python3 "$plan/review.py"
python3 scripts/transfer_report.py "$plan/offscreen" --check-recorded
python3 "$plan/measure.py" target/motion-new.csv --capture
```

For live comparisons build `8c0537f6c` and `9554ff2da` in separate checkouts, using `./scripts/prepare` and `cargo build --locked --release --features presentation-trace --bin glassloom-probe` in each. The first revision includes the travel fixture with the previous planner. Set `BEFORE` and `AFTER` to the absolute paths of the two binaries. Use fresh destinations, keep the windows focused and avoid unrelated input.

```sh
for trial in first repeat; do
    python3 evidence/performance/metal/travel/check.py "target/travel-$trial" \
        --same-plan --capture "$BEFORE" "$AFTER"
done
./scripts/replay-metal target/motion-offscreen --transfers-only
```
