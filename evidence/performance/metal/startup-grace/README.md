# Fewer repeated Metal draws while opening a window

At 60 Hz, every one of six matched windows drew fewer copies of an unchanged frame. The count fell from **33 to 18** across startup and playback. All 3,456 requested positions appeared in the 24-window test, including all 576 warmups. The idle observation found no submissions. **Both end-to-end latency targets remain open.**

## Final comparison

On December 29, 2026, an M2 Max Mac running macOS 27.3.1 used its built-in 120 Hz display at 2×. Both probes ran the same animation on the first available GPUI display callback after a 450 ms delay. Each window requested 24 warmup positions followed by 120 measured positions. The three workloads were 24 independent lenses at 1920 × 1080, grouped lenses at 3840 × 2160 and an opaque control at 1920 × 1080. The 4K drawable was wider than the screen. The runner alternated probes within each workload, then reversed both orders. No user input, VM or simulator ran during collection.

| Requested rate | Scheduler | Extra draws including warmup | GPU ms on extra draws | Total GPU ms | Median window p95, ms |
| --- | --- | ---: | ---: | ---: | ---: |
| 60 Hz | [Previous](display/before/results.json) | 33 | 22.426 | 548.816 | 28.886 |
| 60 Hz | [Revised](display/after/results.json) | 18 | 9.427 | 531.489 | 28.734 |
| 120 Hz | Previous | 0 | 0 | 582.633 | 39.069 |
| 120 Hz | Revised | 0 | 0 | 615.062 | 41.582 |

The GPU columns sum work across six windows per row. Latency is measured from update to visible presentation. All 2,880 measured positions took longer than a single target interval. At 120 Hz the revised median p95 increased by 2.513 ms. The six matched windows split evenly between higher and lower p95. This sample cannot establish a general latency improvement or isolate the cause of the increase.

### What changed

The [earlier trace](../startup-schedule/README.md) identified repeated draws in the final 100 ms of GPUI's startup boost. For an idle animation with no prior input, Metal now has one refresh to confirm a draw between 900 and 950 ms. A repeat can wait only if another callback is queued and the **repeat itself** still falls before 950 ms. A failed acquisition or reported skip can retry immediately. Input retains the full 100 ms recovery period. This adds no timers or display wakeups.

At 60 Hz all 18 eligible draws requested a presentation callback. Two reached the next refresh after 950 ms and retried at 953.383 and 953.058 ms. The other 16 repeats followed draws in the final reserve. At 120 Hz all 36 eligible draws advanced continuously, so none needed a new receipt. Eligibility and actual callbacks are recorded separately. The delayed 30 Hz case has a [state-machine regression test](../../../../patches/glass_pacing.rs). Physical slow-refresh displays remain untested.

### Earlier timer runs

The [initial change](results.json) at `f1519c1a4` reduced 60 Hz repeats from 31 to 13 in separate twelve-window runs. Total GPU time and median p95 rose at both rates. That version checked the reserve only on the original draw. The [two alternating trials](alternating-1/README.md) then each missed the first warmup position in one 120 Hz window around 500 ms after opening, before the changed scheduler branch. Both trials are retained as failures.

A free-running timer can publish step one just before a display callback publishes step two. The original timer test stays available. The separate display-start test records a marker in the native callback, checks the marker on both builds and still requires every warmup and measured position. The new test does not resolve the original free-running timer failures.

## Repeat

From the repository root, regrade all four studies without opening windows.

```sh
study=evidence/performance/metal/startup-grace
python3 scripts/startup_frames.py "$study" --check-recorded --against evidence/performance/metal/startup-schedule
python3 scripts/check_startup_attempts.py
python3 scripts/startup_frames.py "$study/display/after" --display-start --check-recorded --against "$study/display/before"
```

For a live comparison, use two clean working trees. Build the previous scheduler at `63ec433c0` with only `src/frame_study.rs` and `reference/FrameTrace.m` copied from `aca6094c8`. Build the revised scheduler at `aca6094c8`. In each tree run `./scripts/prepare` and `cargo build --locked --release --features presentation-trace --bin glassloom-probe`. On a 120 Hz Mac, close simulators and VMs and keep the windows in front without input. Set `BEFORE` and `AFTER` to the two absolute executable paths. From the revised checkout choose a fresh output directory.

```sh
python3 scripts/startup_frames.py target/metal-display --display-start --capture-pair "$BEFORE" "$AFTER"
```

Omit `--display-start` to stress the original timer path in a separate directory. The two modes cannot be mixed in a comparison.
