# Redraws after the last wheel event

Glassloom 0.3.0-dev.1 now keeps the presentation receipt for the latest input scene on the ordinary three-drawable Mac queue. When Metal reports a finite positive presentation time for that scene, the window can stop submitting copies. A skipped drawable or a missing callback leaves retries available after the existing guard. A retry can confirm that same scene. A dirty redraw, a cancelled wake or a new layer discards the receipt. Explicit presentations and updates still run.

## Work saved

The [32 traces](results.json) compare the same ordered input path before and after this change. Each row combines eight trials with 24 visible controls. Both builds showed every measured change in order. Every repeated submission was for the endpoint. No commands were submitted in the last second of any trial.

| Requested rate | Build | Changes shown | Endpoint repeats | GPU time in repeats, ms | Total GPU time, ms | Changes per second |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 60 Hz | Before | 960/960 | 925 | 1,290.64 | 2,533.26 | 60–60.25 |
| 60 Hz | After | 960/960 | 0 | 0 | 1,262.33 | 59.75–60.25 |
| 120 Hz | Before | 960/960 | 928 | 1,318.46 | 2,911.76 | 119–120 |
| 120 Hz | After | 960/960 | 7 | 10.63 | 1,607.49 | 120 |

This removed 1,846 of 1,853 repeats. GPU times sum command-buffer durations across these particular traces, including the period after input stopped. They do not measure battery drain. The 60 Hz runs still contain uneven intervals. At the requested cadence the estimated number of missed slots was 103 before and 101 after. At 120 Hz it was one before and zero after. These estimates use the gaps between first presentations on a variable-refresh display.

## Where the time goes

Each number below is the median of eight trial p95s in milliseconds for the **first displayed drawable** of each change. Columns overlap. For example, the time waiting for a drawable is part of the time to encode. Quantiles cannot be added.

| Rate | Build | Event queue to handler | Update to encode | Drawable wait | Encode to GPU | GPU | GPU end to display | Update to display | Queue to display |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 60 Hz | Before | 0.178 | 3.139 | 0.135 | 0.920 | 1.651 | 24.663 | 28.696 | 28.886 |
| 60 Hz | After | 0.181 | 3.167 | 0.128 | 0.893 | 1.597 | 24.793 | 28.784 | 28.935 |
| 120 Hz | Before | 9.187 | 9.075 | 8.062 | 0.845 | 2.106 | 30.255 | 40.572 | 48.867 |
| 120 Hz | After | 9.319 | 9.218 | 8.023 | 0.850 | 2.099 | 30.288 | 40.538 | 48.851 |

**All 32 trials missed the one-period update-to-display budget.** Active latency changed little. At 120 Hz the wait for a drawable alone approaches a refresh period, and the longest delay occurs after GPU completion. Test queue depth and wake timing together. Keep measuring from event enqueue as well as handler entry so moving the wait outside the handler cannot produce an artificial gain. The [button comparison](../../../interaction/apple-27/confirmed-input/README.md) checks a separate workload against SwiftUI.

## Repeat the study

On December 27, 2026 an Apple M2 Max ran macOS 27.3.1 (26C91), driver 363.5.5, Aqua at 2× and a 3456 × 2234 display with a maximum of 120 Hz. The larger drawable extends beyond the physical screen. The test uses local wheel events in a focused window, standard pacing, three synchronized drawables and a moving photo. It covers 1920 × 1080 and 3840 × 2160, 24 individual lenses or three rows of eight sharing a lens per row, 60 and 120 requested changes per second and both launch orders. Each trial has 24 warmup changes, 120 measured changes and 2.5 seconds to observe the tail.

The [receipts](captures.json) identify the exact optimized probes and input traces. The first probe used the Rust sources at `fa1f02b1b`. The second used those sources with only the production changes in [glass_pacing.rs](../../../../patches/glass_pacing.rs) from `7edf099de`. Build each from a separate checkout using `./scripts/prepare` and `cargo build --locked --release --features presentation-trace`. Keep other demanding work off the Mac and leave the focused window alone.

```sh
python3 scripts/ordered_wheel.py target/ordered-recheck --capture "$BEFORE" "$AFTER"
```

To verify the archive on any host, run the following from the repository root.

```sh
python3 scripts/ordered_wheel.py evidence/performance/metal/ordered-repeats --check-recorded
```
