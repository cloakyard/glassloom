# Do fewer redraws keep wheel motion smooth?

**Keep the current scheduler.** With 60 Hz input, the experimental build nearly eliminated repeat draws. In five of six runs its p95 interval between distinct images rose from 16.67 ms to 25 ms. The median delivery rate still read 60 Hz. The [experimental patch](pending.patch) stays here for replay only. Glassloom does not apply it.

## What changed

Both builds use GPUI's opt-in confirmed redraw policy and three synchronized drawables. If a display tick ran an animation callback without making the scene dirty, the candidate could defer one speculative redraw while the prior image awaited presentation. A second tick, failed presentation, missing drawable or explicit redraw still had a path to draw.

The [probe](../../../../src/frame_study.rs) schedules a local AppKit wheel event on display callbacks and moves a photo one point when GPUI receives the matching event. Timing starts just before constructing the event. The [AppKit helper](../../../../reference/appkit.m) dispatches it asynchronously to the view on the main queue. This excludes the physical device and system input queue. The photo's encoded position identifies each submission, including repeated draws. Only the first positive presentation timestamp counts toward delivery.

## Results on December 27, 2026

The Apple M2 Max ran macOS 27.3.1 build 26C91 with a 3456 × 2234 built-in display at 2×. The 4K drawable extended beyond the display. Each build ran 24 independent buttons at 1080p and 4K, and three shared rows of eight at 4K. The second pass reversed both workload order and which build ran first in every pair.

Each row below combines six runs. We discarded 24 warm-up events per run and measured the next 120. Repeat counts include extra draws of the last scene. GPU time sums command execution for those repeats. The final column gives the median of the six p95 times from event construction to the first reported presentation.

| Requested | Build | Submissions | Repeats | GPU time on repeats | Estimated missed intervals | Event to screen |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 60 Hz | Current | 1,452 | 732 | 1,120.1 ms | 0 | 37.44 ms |
| 60 Hz | Candidate | 735 | 15 | 21.1 ms | 60 | 37.42 ms |
| 120 Hz | Current | 739 | 19 | 31.4 ms | 1 | 37.46 ms |
| 120 Hz | Candidate | 739 | 19 | 31.2 ms | 1 | 37.44 ms |

At 60 Hz, all 714 mid-stream repeats disappeared. The longest intervals between successive event dispatches, handlers and first encodes stayed below 20 ms for both builds. The candidate had 60 gaps of roughly 25 ms in 714 first-presentation intervals, distributed across all six runs. The current build had none. These are estimates against the requested period on a variable-refresh display. They do not establish which part of the display pipeline caused the delay.

All 2,880 measured updates reached the screen, with no missing callbacks, skipped drawables or stale scenes. The last second of each 2.5 s pause had zero submissions. All 24 runs exceeded the one-refresh p95 budget even when timing started at the scene update. No power measurement was taken.

## Reproduce

Run this from the repository root to check [the report](results.json) against all 24 traces. The [capture list](captures.json) records the successful launch order and SHA-256 digests. For this run the digests were computed from the retained binaries and traces after capture, using the launch log. New runs record them as part of the capture. Verification checks reproducibility separately from the latency target.

```sh
python3 scripts/wheel_pacing.py evidence/performance/metal/wheel --check-recorded
```

For fresh captures use a 2× Mac with Xcode, Rust, a 120 Hz display and standard Aqua settings. Keep the probe in focus and leave the wheel alone. A detected interruption gets one retry. A timing miss stays in the data. Both builds below use the wheel instrumentation at `0b8407571` and the original button code at `6b3e896e9`, matching the study. Only the temporary GPUI copy receives the patch.

```sh
set -e
root="$PWD"
mkdir -p "$root/target"
work=$(mktemp -d "$root/target/wheel.XXXXXX")
mkdir "$work/repo"
git archive 0b8407571 Cargo.toml Cargo.lock build.rs rust-toolchain.toml artwork crates patches ports reference scripts shaders src | tar -x -C "$work/repo"
git show 6b3e896e9:crates/glassloom/src/button/pressure.rs > "$work/repo/crates/glassloom/src/button/pressure.rs"
(
    cd "$work/repo"
    export CARGO_TARGET_DIR="$work/cargo" CARGO_BUILD_BUILD_DIR="$work/cargo"
    GLASS_DEPS_DIR="$PWD/.deps" ./scripts/prepare
    cargo build --release --locked --features presentation-trace
    cp "$work/cargo/release/glassloom-probe" "$work/before"
    patch -p1 -d .deps/gpui < "$root/evidence/performance/metal/wheel/pending.patch"
    cargo build --release --locked --features presentation-trace
    cp "$work/cargo/release/glassloom-probe" "$work/after"
    cargo clean
)
python3 scripts/wheel_pacing.py "$work/capture" --capture "$work/before" "$work/after"
```
