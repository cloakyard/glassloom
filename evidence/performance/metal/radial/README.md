# Moving circles with smaller backdrop transfers

Over 120 one-pixel steps the [Metal planner](../../../../patches/glass_region.rs) reduced the number of copies from 449 to 400. The copied area fell **21.5% at 1080p and 19.0% at 4K**. All 3,840 measured wheel updates appeared in order. **The 4K response to input got slower at p95.** The one-refresh latency check stays open.

## What changed

For an ordinary Regular circle, the vertex shader rounds the quad outward. An integral edge ends exactly where the next texel starts. A fractional edge can still require a barrier. At 2×, a horizontal offset of 8 px now lets all 24 circles share one snapshot in either direction. At 4 px and 12 px the order still determines which side needs eight snapshots.

The planner keeps the same texture origins, filter margins and mip levels. After merging compatible strips it copies only the union of the required sample areas. Continuous corners, shadows, special materials and groups retain their existing bounds.

[156 draw comparisons](offscreen/circles.json) matched fresh snapshots in paint order with zero RGB error. Between the reference and candidate the test writes magenta into the untrimmed transfers so stale data cannot mask a missed read. The [transfer replay](offscreen/results.json) also passed 41 margin cases and 192 paired draws. These were M2 Max pixel tests. Other checks ran in parallel during the offscreen replay, so the timing analysis below uses only the live windows.

## Two rounds of 16 live Mac windows

| Drawable | Base pixels copied | Total GPU time in ms | GPU p95 in ms | Wheel enqueue to screen p95 in ms |
| --- | ---: | ---: | ---: | ---: |
| 1920 × 1080 | 75,350,016 → 59,148,864 | 107.77 → 96.63 | 1.662 → 1.725 | 29.08 → 28.57 |
| 3840 × 2160 | 64,884,736 → 52,576,768 | 134.74 → 133.07 | 1.912 → 2.029 | 29.09 → 33.23 |

These are medians over eight launches per build and size, pooling the [first round](first/results.json) and [repeat](repeat/results.json). Each round included both launch orders and 60 and 120 Hz wheel input. Counts describe one draw per step. GPU times use the first displayed drawable per step. The p95 columns use each launch's percentile before taking the median. Four warmup positions out of 768 did not appear. No launch submitted work in the last idle second.

The 1080p enqueue-to-screen p95 fell from 33.27 to 28.12 ms in the first round and rose from 28.88 to 37.13 ms in the repeat. At 4K both rounds got worse. Median per-run p95 from GPU completion to presentation at 4K rose from 25.79 to 27.52 ms. All 32 windows missed the target. Keep investigating presentation and queue depth before claiming faster interaction. These results compare two Rust builds and do not establish a lead over SwiftUI.

The [moving grid protocol](../travel/README.md) uses an M2 Max on macOS 27.3.1, a focused 2× window and a built-in 3456 × 2234 display at up to 120 Hz. The 4K drawable extends beyond the screen. Each AppKit wheel event moves the 24 circles and their labels right by one device pixel and the photo left by two. Each launch has 24 warmups, 120 measured events and a 2.5 second idle period.

## Where does the time go?

At 60 Hz, all 1,920 measured updates finished GPU work within 16.67 ms of enqueue. **1,695 then waited more than another 16.67 ms for presentation.** At 120 Hz every update spent more than one requested interval between GPU completion and presentation. The next experiment should isolate how long completed frames stay queued. At 1080p and 120 Hz, also check why p95 time acquiring a drawable rose from 6.72 to 12.21 ms.

Each row covers 480 updates in four launches. Times are medians of per-run p95 values in ms. The last two columns count individual updates where enqueue to GPU completion or GPU completion to presentation exceeded 1,000 divided by the requested rate in Hz. Drawable wait is part of enqueue to GPU end. Percentiles describe separate distributions and cannot be added. These intervals use the system's presentation timestamp, with no independent measurement of scanout.

| Width | Hz | Build | Drawable wait | Enqueue to GPU end | GPU end to screen | Enqueue to screen | Late GPU end | Long presentation wait |
| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1920 | 60 | before | 0.16 | 6.14 | 25.14 | 28.58 | 0 | 435 |
| 1920 | 60 | after | 0.14 | 5.37 | 24.91 | 28.14 | 0 | 433 |
| 1920 | 120 | before | 6.72 | 9.70 | 34.75 | 42.58 | 201 | 480 |
| 1920 | 120 | after | 12.21 | 14.65 | 38.57 | 47.22 | 216 | 480 |
| 3840 | 60 | before | 0.16 | 6.37 | 24.98 | 28.40 | 0 | 404 |
| 3840 | 60 | after | 0.15 | 6.07 | 24.69 | 28.31 | 0 | 423 |
| 3840 | 120 | before | 4.47 | 8.64 | 30.37 | 37.93 | 25 | 480 |
| 3840 | 120 | after | 4.32 | 8.72 | 30.96 | 38.89 | 40 | 480 |

At 4K the revised 60 Hz median improved by 0.09 ms and the 120 Hz median regressed by 0.96 ms. The larger difference in the pooled results reflects how the eight run percentiles sort across rates. Use the [rate breakdown](stages.py) for comparisons at a specific refresh target.

## Reproduce

Run from the repository root. The [grader](../travel/check.py) verifies trace hashes, launch order, focus, the 16 positions of both transfer cycles and the per-launch summaries.

```sh
study=evidence/performance/metal/radial
for round in first repeat
do
  python3 "$study/../travel/check.py" "$study/$round" --radial --check-recorded
done
python3 scripts/transfer_report.py "$study/offscreen" --check-recorded
python3 "$study/stages.py" --check-recorded
```

To rerun the pixel tests, use `./scripts/replay-metal target/radial --transfers-only` with Xcode, Rust, NumPy and Pillow. For new live runs use the [travel build instructions](../travel/README.md#reproduce) with archive `bcc9ab6a3` and the revised planner from `8baffcf65`. Keep the same motion fixture and launch hooks. Add `--radial` to each capture command and use a fresh output directory for each round.
