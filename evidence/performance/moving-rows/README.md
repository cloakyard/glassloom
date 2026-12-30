# Planning a moving row of glass

Moving a 24-lens row one pixel at a time took **11.7% less CPU time on Mac** and **16.3% less on Windows ARM64** at Rust optimization level 3. These are changes to transfer planning. Screen latency still exceeded the 0.3 target at both 60 and 120 Hz.

## What the renderer reuses

The [shared planner](../../../patches/glass_region.rs) checks whether the first two lenses, the middle and the end of a row have moved. When the row travels together, it can resolve the whole row in order. Sampling only chooses a strategy. Both paths account for every input, including changes to blur, clipping and dependencies between lenses. The renderer still draws the current content.

A first attempt overestimated how often the whole row moved. The middle check preserves incremental updates when only a few handles move. A fractional shift of a circle inside its existing write bounds can stay on the incremental path. A single lens still takes the direct path.

## CPU time

The [comparison](../metal/plan/motion/bench.rs) builds the planner at `7cf524d62` and the revision at `2dfb09b4b` into one executable. Both cached planners must match their own fresh plans and each other on 19,584 groups per run. The checks compare copy and blit rectangles, draw masks and mip counts across three viewport sizes in both directions. Each workload then runs three warmups and 12 measured rounds of 4,096 calls at 1920 × 1080. The two caches and a fresh plan rotate through all three timing slots.

Median nanoseconds per group of 24 lenses, December 30, 2026, Rust 1.101.0. The Mac was an Apple M2 Max running macOS 27.3.1 (26C91). Windows 11 ARM64 ran in UTM on the same machine. We stopped both VMs for the Mac benchmarks.

| Motion | [Mac level 3](mac/bench-3.csv) | [Mac repeat](mac/repeat-3.csv) | [Windows level 3](windows/bench-3.csv) |
| --- | ---: | ---: | ---: |
| Horizontal, 1 px | 1,116 → 985 | 1,107 → 972 | 1,156 → 968 |
| Horizontal, ¼ px | 891 → 843 | 881 → 851 | 942 → 901 |
| Vertical, 1 px | 1,004 → 890 | 978 → 883 | 1,050 → 877 |
| Diagonal | 1,133 → 1,009 | 1,093 → 971 | 1,150 → 966 |
| Crossing | 1,106 → 1,004 | 1,087 → 968 | 1,165 → 969 |

At level 3, 40 of 51 medians fell on Mac, 35 on repeat and 42 on Windows. At level 1 the counts were [41 on Mac](mac/bench-1.csv), [43 on repeat](mac/repeat-1.csv) and [39 on Windows](windows/bench-1.csv). Some sparse edits cost more. Moving only the first two of three lenses took 154 → 174 ns on Windows at level 1. Moving the first two and last of 24 took 342 → 353 ns on Mac and 371 → 383 ns on Windows at level 3. Two stationary untagged lenses on Mac took 18.49 → 31.85 ns in the first level 3 run, then 16.04 → 16.90 ns in the repeat. The fresh control also varied between runs.

### Direct3D draw records

The [D3D11 test](../../../crates/glassloom/tests/d3d11.rs) alternates between two positions a quarter pixel apart. This measures a different motion from continuous travel. An initial run overlapped a host build, so we isolated the [recorded measurements](windows/paired.csv). After one warmup cycle we reversed build order each cycle, retaining four cycles of 12 pairs of 4,096 calls. The CSV calls the final implementation `middle`.

| D3D11 cached planning, ns per call | Level 3 | Level 1 |
| --- | ---: | ---: |
| 8 lenses, one moves | 164.5 → 164.5 | 294 → 306.5 |
| 8 lenses, all move | 275 → 275 | 558 → 318 |
| 24 lenses, stationary | 137 → 137.5 | 331.5 → 313 |
| 24 lenses, one moves | 665.5 → 664 | 1,068.5 → 1,056 |
| 24 lenses, all move | 1,006 → 966.5 | 1,946 → 1,148.5 |

[44 WARP tests](windows/warp/tests.txt) and [six VirtIO tests](windows/virtio/tests.txt) passed at level 3. All 40 PNG hashes per renderer, 15 transfer schedules and error summaries per renderer and motion measurements over 2,021 positions per renderer matched the [earlier Windows replay](../../windows/arm64/plan/README.md). These checks cover a Windows VM and exclude physical GPU timing.

## Metal rendering and delivery

The [before](reference/results.json) and [after](offscreen/results.json) offscreen runs matched on 41 margins, 156 circle layouts, 314 clear groups and the schedules and error measurements for eight moving-photo cases with 192 paired draws. The clear groups matched a sequential render exactly. Against a conservative grouping the largest channel difference was 1/255. GPU durations vary and the offscreen runs ran alongside other checks.

We ran the [travel fixture](../metal/travel/check.py) in isolation with two release probes differing only in the planner. AppKit wheel events move 24 circular lenses over a moving photo. Each series reverses launch order and includes 1920 × 1080 and 3840 × 2160 drawables on a 3456 × 2234 display at 2×. The 4K drawable exceeds the display width. Each window has 24 warmups, 120 measured updates and one idle second.

**Rejected series.** The [baseline at 60 Hz](rejected/reverse-1920-independent-60-before.json) presented step 61 at 1,026.51 ms. A second copy of 61 reached the screen at 1,059.84 ms, after 62 at 1,051.51 ms. We retained all [16 traces](rejected/captures.json) and excluded the entire series from the timing comparison. The planner change makes no attempt to correct the order of presentation.

**Fresh series.** All 1,920 measured updates in the [full rerun](live/results.json) reached the screen in order. No idle submissions occurred. The table reports medians of the two launch orders’ queue-to-screen p95 values in milliseconds. All windows missed the one-interval latency budget.

| Drawable | 60 Hz | 120 Hz |
| --- | ---: | ---: |
| 1920 × 1080 | 28.89 → 29.06 | 42.45 → 40.23 |
| 3840 × 2160 | 28.86 → 28.93 | 33.06 → 40.70 |

The [per-frame diagnostic](deadlines.json) shows that the wait after GPU completion alone exceeded one target interval on 1,882 of 1,920 updates. GPU execution never consumed a full interval. In the forward 4K 120 Hz candidate run, the update at the 95th percentile took 44.11 ms from handling to presentation. GPU execution took 0.76 ms and another 39.20 ms passed before display. In the reverse order the corresponding total was 37.15 ms. The CPU improvement does not establish a reduction in end-to-end latency.

### Independent repeat

The [second complete run](confirm/results.json) used the same probes and delivered another 1,920 updates in order with no idle draws. At 120 Hz the 4K result changed direction, from 37.80 to 34.72 ms. The 1080p result also changed direction, from 38.21 to 42.65 ms. At 60 Hz both sizes were slightly slower again. The [repeat breakdown](confirm-deadlines.json) found 1,853 more updates that waited longer than one interval after GPU completion.

Across all four launches of each configuration, the median 4K queue-to-screen p95 at 120 Hz rose from 33.09 to 38.81 ms. The 1080p figure went from 40.53 to 40.23 ms. At 60 Hz, the corresponding results were 28.77 → 28.98 ms at 4K and 28.87 → 29.06 ms at 1080p. Keep the frame-delivery check open. The next experiment should isolate presentation queue depth and late redraws with the planner held fixed.

## Reproduce

Run from the repository root with the baseline commit available. Use an unused filename for a new capture. The first command grades the saved CPU and readback results. The second compiles the current planner for a new comparison.

```sh
rows=evidence/performance/moving-rows
python3 "$rows/measure.py"
python3 "$rows/measure.py" --capture target/row-3.csv --level 3
python3 scripts/metal_deadlines.py travel "$rows/live" --windows --check-recorded "$rows/deadlines.json"
python3 scripts/metal_deadlines.py travel "$rows/confirm" --windows --check-recorded "$rows/confirm-deadlines.json"
```

Repeat at level 1 with another path. For Windows, compile the same benchmark with the `aarch64-pc-windows-gnullvm` target, run it with `--extended` inside the guest and follow the [D3D11 replay instructions](../../windows/arm64/plan/README.md#reproduce). For Mac, follow the [paired release build procedure](../metal/plan/motion/README.md) with the two planner revisions above and keep the other sources fixed. The strict motion check verifies the trace hashes, display order and exact work at every position.

```sh
scripts/replay-metal target/row-metal --transfers-only
python3 scripts/transfer_report.py target/row-metal
python3 evidence/performance/metal/travel/check.py target/row-live --same-plan --capture "$BEFORE" "$AFTER"
python3 scripts/metal_deadlines.py travel target/row-live --windows
```
