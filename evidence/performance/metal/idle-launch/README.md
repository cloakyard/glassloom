# Fewer idle submissions before the first wheel event

The [Metal pacing change](../../../../patches/glass_pacing.rs) reduced pre-input photo draws from **80 to 44** across 12 matched launches per build. Each launch saved three submissions. All 2,880 measured updates appeared in order. **The first positions after a three-second startup pause and active p95 latency remain open.**

The renderer now gives a pending presentation up to three idle opportunities to complete before submitting another copy of the same scene. A zero or invalid timestamp permits the next retry. A confirmed presentation survives a late skip. The guard arms after a successful encode, clears on invalidation and leaves input, required draws and the existing late idle refresh alone.

## Startup

Each row combines four launches per build, two requested rates and two run orders. The quiet interval runs from the last photo encode to the first input epoch. First movement is the median time from the first AppKit wheel enqueue to the first visible new position. That position can belong to a later input.

| Startup timer | Observed quiet interval, ms | Pre-input draws, before → after | Missing initial positions, before → after | First movement, ms, before → after |
| --- | ---: | ---: | ---: | ---: |
| 450 ms | 406–456 | 24 → 12 | 0 → 0 | 24.868 → 20.719 |
| 1.5 s | 678–703 | 28 → 16 | 0 → 0 | 28.919 → 25.633 |
| 3 s | 2,189–2,197 | 28 → 16 | 11 → 10 | 66.340 → 58.105 |

The existing late refresh already kept step one visible at 1.5 s on this workload, a change since the [earlier cadence study](../cadence/README.md). At three seconds every launch missed steps one and two at 60 Hz and at least the first three at 120 Hz. One baseline run missed step four too. Metal returned zero for those presentations. All callbacks arrived. The small sample supports the repeated reduction in submissions. A change of one skipped position provides little evidence of improved wake latency.

## Active movement

Steps 25–144 form the measured sequence after 24 startup steps. Times below are medians of six window p95s per rate and build, in milliseconds. Independent percentiles overlap and cannot be summed.

| Requested rate | Build | Enqueue to handler | Drawable wait | GPU execution | GPU end to display | Handler to display | Enqueue to display |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 60 Hz | Before | 0.205 | 0.171 | 1.861 | 24.737 | 28.960 | 29.088 |
| 60 Hz | After | 0.194 | 0.163 | 1.937 | 24.836 | 28.940 | 29.067 |
| 120 Hz | Before | 0.171 | 11.806 | 1.958 | 37.805 | 48.071 | 48.438 |
| 120 Hz | After | 0.167 | 11.367 | 1.971 | 37.802 | 48.309 | 48.587 |

All 24 windows exceeded a one-interval latency budget. The 60 Hz runs delivered 60 updates per second. At 120 Hz the baseline delivered 107.37–116.10 and the candidate delivered 107.37–112.44 updates per second. Both spent considerably longer waiting for presentation than executing GPU commands. No window submitted another frame during the last second of its 2.5 s settling interval.

## Reproduce

Measured December 27, 2026 on an Apple M2 Max, macOS 27.3.1 (26C91), Metal driver 363.5.5, Xcode 27.3. The focused light 2× window used the built-in 3456 × 2234 display with a maximum of 120 Hz. Each 1920 × 1080 drawable showed a moving photo under 24 independent lenses with eight backdrop copies totaling 884,736 pixels. Both probes used scripted AppKit wheel events, standard pacing, ordered input and three synchronized drawables. The timestamps describe app delivery and Metal presentation. Physical input, scanout, power consumption, other displays and comparative SwiftUI performance remain unmeasured.

Verify the [recorded results](results.json) and [capture hashes](captures.json) from the repository root with Python 3.10 or later.

```sh
study="$PWD/evidence/performance/metal/idle-launch"
python3 -B "$study/check.py" "$study" --check-recorded
```

To collect a fresh series, use a spare foreground session on a Mac with the pinned Rust and Xcode toolchains. Both binaries include the [timer and counter patch](probe.patch). The [measured candidate](candidate.patch) captures the exact experimental source before naming the states and adding unit tests. The second pass reverses both workload and binary order. Leave the window active until all 24 launches finish.

```sh
set -eu
study="$PWD/evidence/performance/metal/idle-launch"
work="$(mktemp -d)"
mkdir "$work/repo"
git archive 8827497a8 Cargo.lock Cargo.toml LICENSE build.rs rust-toolchain.toml src crates reference scripts patches 'ports/*.steps' ports/windows/renderer shaders artwork | tar xf - -C "$work/repo"
(
  cd "$work/repo"
  export CARGO_TARGET_DIR="$work/cargo" CARGO_BUILD_BUILD_DIR="$work/cargo"
  export GLASS_DEPS_DIR="$PWD/.deps" CARGO_INCREMENTAL=0
  patch -p1 < "$study/probe.patch"
  for build in before after
  do
    if [ "$build" = after ]; then patch -p1 < "$study/candidate.patch"; fi
    ./scripts/prepare
    cargo build --locked --release --features presentation-trace -j 10
    cp "$work/cargo/release/glassloom-probe" "$work/$build"
  done
  cargo clean --target-dir "$work/cargo"
)
python3 -B "$study/check.py" "$work/runs" --capture "$work/before" "$work/after"
```
