# The first Metal frame after a pause

**Keep three synchronized drawables as the default.** In [32 focused windows](live/results.json) the first position after a pause failed to appear four times. All four were 120 Hz restarts. Three occurred at the original queue depth, including one in the fixed build. The fourth followed a switch to two. The results rule out changing depth as a necessary condition for this failure.

## Why measure the first position separately?

The [previous trial](../variable-depth/README.md) changed queue depth during a gesture. This trial changed it only during a pause and only after every prior drawable completed and presented. The fixed and adaptive builds both inspected the completed stream 300 ms after update 72. Both waited another 120 ms before starting the next gesture. The callback for step 73 was the first one after the pause. It had no warmup exemption.

| Queue policy at restart | Windows | First position shown | Measured positions shown | Warmups missing |
| --- | ---: | ---: | ---: | ---: |
| Fixed at three | 16 | 15 | 1,919 / 1,920 | 1 |
| Adaptive, stayed at three | 9 | 7 | 1,078 / 1,080 | 1 |
| Adaptive, switched to two | 7 | 6 | 839 / 840 | 0 |

All 4,608 events reached the application. Each missing position had a completed command buffer and an explicit zero presentation timestamp. The only other losses were two instances of update 1 during warmup. All displayed positions stayed in order. All 32 final idle seconds had zero submissions. Every measured position that appeared exceeded its one-period handler-to-display budget.

| Initial and returning input in Hz | Windows per build | Adaptive switches | Enqueue to display p95 in ms, fixed → adaptive | Estimated missed slots, fixed → adaptive |
| --- | ---: | ---: | ---: | ---: |
| 120 → 120 | 8 | 4 | 33.29 → 29.12 | 14 → 19 |
| 120 → 60 | 4 | 3 | 28.96 → 28.25 | 37 → 51 |
| 60 → 120 | 4 | 0 | 33.18 → 41.31 | 4 → 11 |

Times are medians of per-window p95s for displayed positions during the second gesture. Slot estimates use gaps between displayed positions at the requested cadence and exclude the pause. Neither statistic counts a missing first position. The 60 → 120 group used identical limits throughout. Its variation shows why attributing the timing differences to queue depth alone would be misleading. Before changing any default, compare the first drawable with the window stream across repeated launches and pauses, including on a physical 4K screen.

## Workload and decision

The [probe](probe.patch) ran on an Apple M2 Max, macOS 27.3.1 (26C91), AGXMetalG14X driver 363.5.5, with a built-in 3456 × 2234 display supporting 120 Hz. The 3840 × 2160 drawable exceeded the physical screen. The focused 2× window used Light appearance with standard contrast and transparency. Each AppKit wheel event moved 24 regular circles one device pixel right and the photograph two pixels left. At 120 → 120 both 1920 × 1080 and 3840 × 2160 used independent circles and three shared rows. Rate changes used independent circles at 1080p and shared rows at 4K. The second pass reversed both launch and workload order.

After a 450 ms startup, the first 72 steps included 24 warmups. A test-only rule examined the last 24 handler intervals and the corresponding first presentations. It required a mean interval below 12 ms, at least four handler-to-display delays over 33⅓ ms, all 72 positions shown in order and no incomplete or skipped drawables. The rule used no knowledge of the returning rate. Only the adaptive build acted on it. Both builds recorded another 72 steps. The candidate restored three drawables after 250 ms and the final observation ran for another 2.25 s. These are scripted AppKit events. This study measures neither SwiftUI nor physical touch latency.

## Reproduce

The [grader](check.py) checks launch receipts, replays each decision, verifies the actual synchronized limits and compares transfer work per step. From the repository root run the following command.

```sh
study="$PWD/evidence/performance/metal/gesture-depth"
python3 "$study/check.py" "$study/live" --check-recorded
```

For a new capture on a matching Mac, keep the foreground free until the last window closes. Apply the probes to an isolated checkout.

```sh
set -eu
study="$PWD/evidence/performance/metal/gesture-depth"
work="$(mktemp -d)"
mkdir "$work/repo"
git archive 81e88634c Cargo.toml Cargo.lock LICENSE artwork build.rs crates patches ports reference rust-toolchain.toml scripts shaders src | tar xf - -C "$work/repo"
(
  cd "$work/repo"
  export CARGO_TARGET_DIR="$work/cargo" CARGO_BUILD_BUILD_DIR="$work/cargo"
  export GLASS_DEPS_DIR="$PWD/.deps" CARGO_INCREMENTAL=0
  patch -p1 < "$study/../idle-launch/probe.patch"
  patch -p1 < "$study/../travel/motion.patch"
  patch -p1 < "$study/probe.patch"
  unset GLASS_STUDY_FLEX
  for build in before after
  do
    if [ "$build" = after ]; then export GLASS_STUDY_FLEX=1; fi
    ./scripts/prepare
    cargo build --locked --release --features presentation-trace
    cp "$work/cargo/release/glassloom-probe" "$work/$build"
  done
  cargo clean --target-dir "$work/cargo"
)
python3 "$study/check.py" "$work/live" --capture "$work/before" "$work/after"
```
