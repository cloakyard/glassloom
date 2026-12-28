# Can a redraw during a pause protect the next gesture?

Keep the current Metal pacing. In [24 window traces](live/results.json), both builds showed every first **position** after a pause, including all 48 restarts after 420 ms. The [extra redraw](refresh.patch) increased repeat submissions from 55 to 112 and their combined GPU time from 52.41 to 95.81 ms. Neither build submitted anything in the last second of any window.

| Requested input rate | Refresh | First positions shown | Repeats | GPU time, all draws | Median window p95 from enqueue |
| --- | --- | ---: | ---: | ---: | ---: |
| 120 Hz | Standard | 40/40 | 24 | 1,266.58 ms | 38.71 ms |
| 120 Hz | Additional at 280 ms | 40/40 | 61 | 1,280.22 ms | 36.67 ms |
| 60 Hz | Standard | 20/20 | 31 | 604.21 ms | 29.08 ms |
| 60 Hz | Additional at 280 ms | 20/20 | 51 | 601.95 ms | 29.06 ms |

One important distinction shows up in the [60 Hz trace](live/reverse-1920-independent-60-before.json). The first drawable after the 1,500 ms hold never presented. A second submission of that position appeared 45.68 ms after enqueue. The standard build also missed [one warmup position](live/forward-1920-shared-120-before.json). Every one of the 2,880 measured positions took longer than its requested frame period to reach the display. Neither the latency target nor the [prior four lost positions](../gesture-depth/README.md) are resolved.

## Workload

The [test harness](holds.patch) starts after 450 ms and dispatches six groups of 24 local AppKit wheel events. The first group warms up the window. Pauses last 180, 420, 420, 750 and 1,500 ms. The prior trial used 72 consecutive steps before a single 420 ms hold. This run changes the history of each restart and cannot attribute the difference between studies to the refresh. The candidate preserves three drawables and the existing 900 ms idle opportunity. A delay past both refresh deadlines produces only one redraw.

Each event moved 24 regular circles one device pixel right over a photograph moving two pixels left. At 120 Hz we tested both independent circles and three shared rows at 1920 × 1080 and 3840 × 2160. At 60 Hz we tested independent circles at 1080p and shared rows at 4K. The second pass reversed workload and launch order. A 2.5 second observation followed the last event.

The Apple M2 Max ran macOS 27.3.1 (26C91), AGXMetalG14X 363.5.5, Light appearance with standard contrast and transparency, and a 2× window. The 4K drawable exceeded the built-in 3456 × 2234 display with a maximum refresh rate of 120 Hz. Times start at synthetic event enqueue and end at Metal presentation. Physical input, scanout and SwiftUI comparisons remain separate.

## Reproduce

The [grader](check.py) checks launch receipts, event intervals, draw order, per-position transfer work, presentation callbacks and idle time. Regrade from the repository root.

```sh
study="$PWD/evidence/performance/metal/restart"
python3 "$study/check.py" "$study/live" --check-recorded
```

For a new capture on a matching Mac, keep the foreground free until the last window closes. Apply the probes to an isolated checkout.

```sh
set -eu
study="$PWD/evidence/performance/metal/restart"
work="$(mktemp -d)"
mkdir "$work/repo"
git archive 2f5551114 Cargo.toml Cargo.lock LICENSE artwork build.rs crates patches ports reference rust-toolchain.toml scripts shaders src | tar xf - -C "$work/repo"
(
  cd "$work/repo"
  export CARGO_TARGET_DIR="$work/cargo" CARGO_BUILD_BUILD_DIR="$work/cargo"
  export GLASS_DEPS_DIR="$PWD/.deps" CARGO_INCREMENTAL=0
  patch -p1 < "$study/../idle-launch/probe.patch"
  patch -p1 < "$study/../travel/motion.patch"
  patch -p1 < "$study/holds.patch"
  for build in before after
  do
    if [ "$build" = after ]; then patch -p1 < "$study/refresh.patch"; fi
    ./scripts/prepare
    cargo build --locked --release --features presentation-trace
    cp "$work/cargo/release/glassloom-probe" "$work/$build"
  done
  cargo clean --target-dir "$work/cargo"
)
python3 "$study/check.py" "$work/live" --capture "$work/before" "$work/after"
```
