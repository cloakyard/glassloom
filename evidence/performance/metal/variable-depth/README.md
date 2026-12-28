# Switching Metal queue depth during movement

**Keep three drawables by default.** Shortening the queue after a sustained run of 120 Hz events helped at 1080p. For 4K shared glass it added 2.89 and 3.09 ms to p95 time from wheel enqueue to screen. These experiments use disposable probes. Applications keep their current [buffering options](../../../../docs/integration.md#choose-metal-buffering).

## Switch on observed input cadence

The first [48 windows](live/results.json) started with three synchronized drawables. The candidate requested two after six consecutive event intervals below 12 ms and went back to three after four consecutive intervals above 14 ms. It restored the default after 250 ms without further input at the end of the sequence. The decision used actual handler times. The harness alone knew the target rate.

| Input in Hz | Windows per build | Enqueue to screen p95 in ms | Wait for drawable p95 in ms | GPU end to screen p95 in ms | Estimated missed slots |
| --- | ---: | ---: | ---: | ---: | ---: |
| 60 | 8 | 28.73 → 28.87 | 0.15 → 0.15 | 24.88 → 24.75 | 154 → 144 |
| 120 | 8 | 34.83 → 32.22 | 3.54 → 8.39 | 28.60 → 22.60 | 17 → 18 |
| 60 → 120 → 60 | 4 | 29.11 → 30.53 | 0.15 → 4.56 | 25.71 → 24.80 | 44 → 39 |
| 120 → 60 → 120 | 4 | 36.30 → 30.43 | 2.17 → 5.81 | 29.48 → 24.35 | 24 → 28 |

All 5,760 measured changes and 1,152 warmups appeared in order. No drawable was skipped and the final idle second was quiet in every run. Every steady 60 Hz window stayed at three, so variation there illustrates measurement noise. Each steady 120 Hz candidate switched once. The mixed trials switched two or three times as expected.

At steady 120 Hz all four 1080p comparisons improved by 8.27–11.48 ms. Both independent 4K comparisons changed by less than 0.02 ms. At 4K with shared rows, time waiting for a drawable rose from 0.13 to 7.99 ms in forward order and from 0.14 to 8.44 ms in reverse. Earlier GPU completion alone cannot account for presentation latency.

## Require evidence of waiting

The [second experiment](pressure.patch) required two consecutive waits longer than one quarter of a 120 Hz interval before switching to two drawables. It uses only the preceding submissions. The [32 additional windows](guard/results.json) repeated the workloads that included a fast segment. Each comparison used a fresh launch of the same fixed-depth binary.

| Input in Hz | Windows per build | Enqueue to screen p95 in ms | Wait for drawable p95 in ms | GPU end to screen p95 in ms | Estimated missed slots |
| --- | ---: | ---: | ---: | ---: | ---: |
| 120 | 8 | 40.51 → 32.28 | 7.00 → 8.21 | 30.91 → 23.05 | 23 → 11 |
| 60 → 120 → 60 | 4 | 37.41 → 35.80 | 3.92 → 4.94 | 30.59 → 29.44 | 34 → 37 |
| 120 → 60 → 120 | 4 | 37.05 → 32.47 | 3.80 → 4.07 | 30.52 → 26.93 | 38 → 26 |

All 3,840 measured updates appeared in order and every window stayed quiet in the last second. The [forward 1080p shared candidate](guard/forward-1920-shared-120-after.json) skipped warmups 1 and 15. Position 15 was the last submission before the queue shortened at step 16. The traces do not establish the cause. A shared 4K trial regressed by 3.04 ms at steady 120 Hz in reverse order and by 6.69 ms on the 60 → 120 → 60 sequence in forward order.

At steady 120 Hz both experiments improved all four 1080p comparisons. At 4K the result depended on launch order and workload. Baseline times varied across rounds, including trials where the candidate never switched. The median changes cannot predict gains for an individual app. Across both experiments every measured update missed its one-period update-to-presentation budget. Before considering a product change, repeat the test on a physical 4K display and resolve failures near the switch itself.

## Measurement conditions

On an Apple M2 Max, macOS 27.3.1 (26C91) and AGXMetalG14X driver 363.5.5, AppKit sent scripted wheel events to a focused light window at 2×. The built-in 3456 × 2234 display supports 120 Hz. The 3840 × 2160 drawable extended beyond it. Each event moved 24 regular circles one device pixel right and the photo two left. The two layouts used independent lenses or three shared rows. Standard contrast, transparency, synchronization and ordered frame requests stayed enabled.

Each launch waited 450 ms before 24 warmups, 120 measured steps and a 2.5 s idle watch. The mixed-rate trials used three blocks of 48 events each, with independent glass at 1080p and shared glass at 4K. The first displayed drawable for each step identifies its presentation time. Times in the tables are medians of per-window p95s. Gap estimates count missed input intervals at the requested rate for that step. They cannot measure physical panel scanout. The fixtures compare Rust builds and exclude physical touch and SwiftUI.

## Reproduce

The [grader](check.py) replays the decisions from the timestamps, checks the actual drawable limits, validates transfer counts and areas per position across launch orders, and checks the presentation receipts. From the repository root run the following commands.

```sh
study="$PWD/evidence/performance/metal/variable-depth"
python3 "$study/check.py" "$study/live" --check-recorded
python3 "$study/pressure.py" "$study/guard" --check-recorded
```

For fresh measurements on the same Mac configuration, keep the foreground session free for the whole run. Use a fresh checkout for the following instrumentation.

```sh
set -eu
study="$PWD/evidence/performance/metal/variable-depth"
work="$(mktemp -d)"
mkdir "$work/repo"
git archive 1f2e547ce Cargo.toml Cargo.lock LICENSE artwork build.rs crates patches ports reference rust-toolchain.toml scripts shaders src | tar xf - -C "$work/repo"
(
  cd "$work/repo"
  export CARGO_TARGET_DIR="$work/cargo" CARGO_BUILD_BUILD_DIR="$work/cargo"
  export GLASS_DEPS_DIR="$PWD/.deps" CARGO_INCREMENTAL=0
  patch -p1 < "$study/../idle-launch/probe.patch"
  patch -p1 < "$study/../travel/motion.patch"
  patch -p1 < "$study/probe.patch"
  unset GLASS_STUDY_FLEX
  for build in before after pressure
  do
    if [ "$build" = after ]; then export GLASS_STUDY_FLEX=1; fi
    if [ "$build" = pressure ]; then patch -p1 < "$study/pressure.patch"; fi
    ./scripts/prepare
    cargo build --locked --release --features presentation-trace
    cp "$work/cargo/release/glassloom-probe" "$work/$build"
  done
  cargo clean --target-dir "$work/cargo"
)
python3 "$study/check.py" "$work/live" --capture "$work/before" "$work/after"
python3 "$study/pressure.py" "$work/guard" --capture "$work/before" "$work/pressure"
```
