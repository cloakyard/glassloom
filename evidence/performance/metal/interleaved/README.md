# Deferring the first speculative redraw

**Keep the current scheduler for 0.3.** The [candidate](candidate.patch) saved work at 60 Hz but missed the first warm-up position in one 120 Hz trial. Mixed latency results do not support enabling it by default.

The [frame audit](../../../interaction/refresh/metal/README.md) found 75 repeats during the measured portion of the 60 Hz runs. During startup, a display link can alternate a fresh dirty draw with an idle opportunity while the previous image is still in flight. The candidate requested confirmation only for interleaved draws. It deferred one speculative repeat when the prior draw was less than 10 ms old and still pending. Explicit input, ordered presentation and dirty redraws kept their existing scheduling.

## Animated photograph

[16 trials](frames/results.json) compared 24 independent lenses at 1920 × 1080 and 24 controls in three shared rows at 3840 × 2160. Each build ran twice per layout and rate with the order reversed for the second pass. Each window had 24 warm-up updates followed by 120 measured updates and one second idle. All 1,920 measured updates appeared. None of the windows submitted during the idle interval. All missed the end-to-end budget.

| Target and build | Warm-up repeats | Missing warm-up positions | Measured repeats | Total measured GPU time | Median window p95 latency | Estimated missed refresh slots |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 60 Hz baseline | 93 | 0 | 15 | 434.48 ms | 29.01 ms | 65 |
| 60 Hz candidate | 4 | 0 | 0 | 413.15 ms | 29.06 ms | 60 |
| 120 Hz baseline | 0 | 0 | 0 | 462.10 ms | 38.31 ms | 11 |
| 120 Hz candidate | 4 | 1 | 0 | 504.01 ms | 42.84 ms | 19 |

The lost position was update 1 of the [reverse 1080p trial](frames/reverse-1920-independent-120-after.json). Total GPU time includes duplicate submissions. The clocks and sample counts differ from the earlier unpaired run. A small number of windows cannot establish a stable difference between policies.

## First movement after startup

The [24 ordered wheel trials](launch/results.json) used the 1920 × 1080 window, 24 independent lenses, one 552,960-pixel copy per draw and three drawables. Each row below pools four windows across both rates. These trials include 96 initial positions per build and delay. All 2,880 subsequent measured updates appeared. No idle work was submitted.

| Delay | Missing initial positions, baseline / candidate | Windows showing step one, baseline / candidate | Median first movement, baseline / candidate |
| --- | ---: | ---: | ---: |
| 450 ms | 0 / 0 | 4 / 4 | 24.63 / 24.85 ms |
| 1,500 ms | 0 / 0 | 4 / 4 | 26.88 / 27.83 ms |
| 3,000 ms | 13 / 10 | 0 / 0 | 66.44 / 55.83 ms |

Both policies lost the first position in every three-second run. Investigate wake-up and presentation after a long pause separately from reducing duplicate draws during continuous animation.

## Reproduce

On December 28, 2026, the two probes used revision `ac734ffcf`, macOS 27.3.1 (26C91), Apple M2 Max, a 120 Hz 3456 × 2234 display at 2×, light appearance and standard contrast and transparency. Both VMs and all simulators were stopped. The 4K window exceeded the display width. These were injected events on the built-in display.

From the repository root, regrade the saved hashes, transfer counts, order, callbacks and timing with Python 3.10 or newer.

```sh
study=evidence/performance/metal/interleaved
python3 -B "$study/frames.py" "$study/frames" --check-recorded
python3 -B "$study/launch.py" "$study/launch" --check-recorded
```

For new captures use the [startup probe patch](../idle-launch/probe.patch) on both builds in a disposable checkout. Apply `candidate.patch` only to the second build. Run `./scripts/prepare` after each patch change, build with `cargo build --release --locked --features presentation-trace`, and save the two probe binaries separately. Use new output folders in place of the recorded ones and replace `--check-recorded` with `--capture /path/to/before /path/to/after`. Keep the probe windows in front throughout each study.
