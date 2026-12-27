# Drawing a vector chart under glass

On the M2 Max the two renderer changes together **cut CPU path encoding time in all 16 paired windows**. They saved 48.6% at 60 Hz and 43.1% at 120 Hz. Dedicated texture allocation for paths fell 80%, saving 129.5 MiB at 4K. The GPU took longer in 13 of the 16 comparisons. At 120 Hz the full command buffer's p95 increased in all eight pairs. The display latency target remains open.

## Window measurements

Each cell shows the median of eight window statistics in milliseconds, before → revised. Each window has equal weight. The comparisons use three optimized binaries, each reused in two studies. The reports contain the SHA-256 of each binary and the individual window statistics. The capture lists link each raw trace to its binary and record launch order.

| Change | Requested Hz | CPU encoding median | GPU p95 | Update to display p95 | Enqueue to display p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Both](results.json) | 60 | 0.6161 → 0.3167 | 2.3070 → 2.4055 | 28.2915 → 27.4720 | 28.3270 → 27.4970 |
| Both | 120 | 0.3972 → 0.2261 | 2.6020 → 2.7240 | 40.1715 → 40.2915 | 48.4550 → 48.5830 |
| [Storage only](targets/results.json) | 60 | 0.3149 → 0.3070 | 2.4870 → 2.5385 | 27.5125 → 29.0815 | 27.5580 → 29.1170 |
| Storage only | 120 | 0.2435 → 0.2587 | 2.7125 → 2.7235 | 40.2640 → 40.3580 | 48.5765 → 48.6835 |
| [Upload only](uploads/results.json) | 60 | 0.6179 → 0.3073 | 2.3855 → 2.5805 | 29.0910 → 27.5060 | 29.1205 → 27.5285 |
| Upload only | 120 | 0.3600 → 0.2304 | 2.6285 → 2.7225 | 40.2105 → 40.3220 | 48.5120 → 48.6105 |

In the [combined comparison](captures.json), the earlier build used temporary vectors and private multisample storage. The revised build wrote directly into the managed instance buffer and used tile memory. At 120 Hz the revised median p95 wait for a drawable was 5.72 ms. From GPU completion to presentation it was 29.19 ms. Shaving CPU encoding time alone did little for latency.

The [storage comparison](targets/captures.json) kept direct uploads on both sides. At 120 Hz four pairs improved and four got worse on GPU p95, with a median change of +0.011 ms between the two sets. At 60 Hz seven of eight pairs got slower on update to display. The [allocation](../transient-paths/README.md) saving was consistent. Storage alone did not reproduce the full 120 Hz GPU increase.

The [upload comparison](uploads/captures.json) kept both multisample textures private. CPU encoding improved in every pair. GPU p95 increased in 13 of 16 pairs, including seven of eight at 120 Hz. At that rate, update to display p95 rose in all eight pairs. This comparison reproduced most of the GPU increase. The runs cannot distinguish changes in GPU frequency, scheduling and cache activity. Compare GPU counters and a path-free control before attributing the GPU difference to a specific mechanism.

All **11,520 measured updates across 96 windows** reached presentation in order. None met a one-period latency budget. There were no submissions in the final idle second. At 60 Hz estimated missed slots changed from 3 to 2 in the combined study, 1 to 0 for storage and 1 to 11 for upload alone. Two shared-row trials contributed nine of the latter eleven. At 120 Hz all three studies had zero estimated misses. Smooth spacing between successive presentations can coexist with a long queue.

## What the clocks cover

The [diagnostic patch](study.patch) adds a 640 × 360 pt clipped vector chart between a moving photograph and 24 controls. Each measured scene has 68 paths and 40,188 vertices. Both 1920 × 1080 and 3840 × 2160 pixel drawables run at each requested rate with individual lenses and shared rows. Each pair runs again in reverse build and workload order. Each foreground window gets 24 warmup updates, 120 measured updates, then 2.5 seconds to settle. Idle counts cover the last second.

- CPU time covers encoding the intermediate path pass, including the upload and reopening the main encoder. View tessellation and the subsequent sprite composite are outside that timer. The window median includes repeat submissions.
- GPU time covers the entire command buffer for the first drawable presented for each measured update. The [geometry benchmark](../path-upload/README.md) checks bytes and upload CPU time separately.
- The first positive Metal presentation timestamp for each scene ends both latency measurements. One clock starts at scripted wheel enqueue and the other at app update. The moving photograph identifies the step. The verifier checks callback completeness, chronological order and the last scene. Individual p95 values cannot be summed.

On December 27, 2026 the host ran macOS 27.3.1 (26C91), Apple M2 Max, AGXMetalG14X 363.5.5, Xcode 27.3 and Rust 1.101.0. All windows used Aqua at 2× with standard contrast, transparency and pacing, ordered input and three synchronized drawables. The built-in 3456 × 2234 panel supports up to 120 Hz. The 4K drawable extended past its edges. Refresh slots are estimates relative to the requested rate. Physical input, panel scanout and a native SwiftUI window remain separate comparisons.

## Replay or recapture

From a full checkout, run `python3 evidence/performance/metal/path-scenes/review.py` on any platform and open `target/path-performance.html`. It regrades these three sets and the [compact layout](../compact-paths/README.md), checks that the same binaries and geometry recur, then writes an offline viewer. Select a comparison and scrub through individual updates. The plot uses each update's first displayed drawable.

For a fresh run use a supported Apple silicon Mac, quit other busy applications and keep the windows in front. The following shell commands create three disposable trees. The shared capture patch stays out of the normal build. Keep each prepared dependency unchanged after applying the diagnostic patch. Use fresh output directories for each measurement.

```sh
set -eu
study="$PWD/evidence/performance/metal/path-scenes"
work=$(mktemp -d)
for version in before private after; do
    tree="$work/$version"
    mkdir -p "$tree"
    git archive c2449d609 Cargo.lock Cargo.toml build.rs crates src reference patches scripts ports | tar -xf - -C "$tree"
    (
        cd "$tree"
        ./scripts/prepare
        if [ "$version" = before ]; then
            (cd .deps/gpui && git apply --reverse --unidiff-zero "$tree/patches/gpui-0.2.2-metal-path-upload.patch")
        fi
        if [ "$version" != after ]; then
            (cd .deps/gpui && git apply --reverse --unidiff-zero "$tree/patches/gpui-0.2.2-metal-path-target.patch")
        fi
        git apply --unidiff-zero "$study/study.patch"
        CARGO_TARGET_DIR="$work/build" cargo build --release --locked --features presentation-trace
        cp "$work/build/release/glassloom-probe" "$work/$version-probe"
    )
done
before="$work/before-probe"
private="$work/private-probe"
after="$work/after-probe"
python3 scripts/path_frames.py target/my-full --capture "$before" "$after"
python3 scripts/path_frames.py target/my-targets --capture "$private" "$after"
python3 scripts/path_frames.py target/my-uploads --capture "$before" "$private"
```

To regrade one capture, use `python3 scripts/path_frames.py target/my-full --check-recorded`. Check [rendered images and pointer sequences](../path-upload/windows.json) separately from timing.
