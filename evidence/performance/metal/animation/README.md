# Metal animation between display ticks

When an animation updates at 60 Hz on a faster display, a callback may schedule another tick without changing the scene. GPUI can then resubmit a scene just to find out if it reached the display. Glassloom now requests confirmation on the original [animation draw](../../../../patches/gpui-0.2.2-metal-animation.patch). This applies to active windows with another callback queued during the first 900 ms of GPUI’s one-second boost, outside the first 50 ms after input. Dirty scenes, forced draws and explicit presentations keep priority.

The [scheduler](../../../../patches/glass_pacing.rs) can wait up to three speculative ticks after a successful encode. A failed acquisition or a reported skip permits a retry. A new scene discards the previous receipt. The last 100 ms of the boost are reserved for ordinary handling of new frames. No new timer or permanent refresh loop is involved.

## What changed

On December 29, 2026, we compared two release builds on an M2 Max running macOS 27.3.1 (26C91). We moved a photo under 24 controls with actual GPUI display callbacks. The test used no pointer or synthetic wheel input. Each build ran independent and opaque controls at 1920 × 1080 and shared rows at 3840 × 2160 in both launch orders. The built-in 3456 × 2234 display ran at 2× with a maximum of 120 Hz. The 4K drawable extended beyond the panel.

The [24 trials](results.json) presented all 3,456 positions in order, including 576 warmup positions. The previous build needed a replacement drawable for one position. Both builds made zero submissions during the final idle second of every trial. The [capture manifest](captures.json) identifies the release probes, individual traces and launch order.

| Requested rate and build | Extra draws during warmup | Extra draws after warmup | Total GPU time including warmup | Median of window p95 update-to-screen times |
| --- | ---: | ---: | ---: | ---: |
| 60 Hz before | 136 | 28 | 682.05 ms | 32.27 ms |
| 60 Hz after | 6 | 27 | 549.01 ms | 28.74 ms |
| 120 Hz before | 0 | 0 | 631.46 ms | 44.63 ms |
| 120 Hz after | 0 | 0 | 615.81 ms | 48.25 ms |

At 60 Hz, 130 of the 131 saved submissions occurred in the first 24 updates of each trial combined. This is primarily a startup saving. The GPU column sums command-buffer durations across six windows per row. It includes skipped draws. Timing uses the first displayed drawable for each of the following 120 updates per window. No window met its 16.7 or 8.3 ms p95 target. At 120 Hz the median p95 rose by 3.62 ms. The system load was variable, including recent simulator shutdown. Repeat under quiet conditions and isolate the cost of confirmation callbacks before drawing latency conclusions.

## Variants excluded from the comparison

An earlier trial without the 100 ms reserve left no retry opportunity for late animation submissions. Two baseline windows also missed the first warmup position. A second experiment requested confirmation only after observing an intervening idle tick. Its 120 Hz runs made two extra submissions against one in the baseline. Four baseline windows there missed the first position. Neither trial passed the full comparison. Their traces are excluded from the table. The acceptance checks still require every warmup position in both builds.

## Repeat

Use the [grader](../../../../scripts/animation_frames.py) and the standard Python library. It checks both build hashes, the ordered trace digests, equal per-draw workloads, time ordering, full delivery, idle work and repeat counts. It reports the latency budgets separately.

```sh
python3 scripts/animation_frames.py evidence/performance/metal/animation --check-recorded
python3 -m unittest discover -s scripts -p test_animation_frames.py
```

For a fresh comparison, prepare the baseline at `eccc1344e` and the revision in separate checkouts. In each, run `./scripts/prepare` and `cargo build --release --locked --features presentation-trace`. With simulators and VMs stopped, run the following command in the revised checkout with the two absolute probe paths and a fresh output directory.

```sh
python3 scripts/animation_frames.py target/animation-comparison --capture "$BEFORE" "$AFTER"
```
