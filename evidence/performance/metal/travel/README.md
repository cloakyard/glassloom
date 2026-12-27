# Moving a grid of circular lenses

**The revised Metal planner used 449 backdrop copies across 120 updates, down from 694.** Each of eight comparisons used less GPU time for the first visible presentation of each step. The 1080p results also show why this alone does not establish a faster response to input.

## Moving windows

The [study](results.json) moved 24 independent Regular circles and their labels to the right by one device pixel per event. The photo moved left by one point. The earlier [stationary study](../circles/README.md) moved only the photo. During travel, the footprint crosses mip boundaries and the safe batch size changes.

| Drawable | Base pixels copied over 120 steps | Total GPU time in ms | GPU p95 in ms | Wheel enqueue to screen p95 in ms |
| --- | ---: | ---: | ---: | ---: |
| 1920 × 1080 | 82,575,360 → 75,350,016 | 151.23 → 111.69 | 1.797 → 1.759 | 36.61 → 38.79 |
| 3840 × 2160 | 71,106,560 → 64,884,736 | 176.66 → 135.82 | 2.123 → 1.915 | 33.03 → 29.09 |

Times are medians across four launches per build and size. The two orders each include a 60 Hz and a 120 Hz trial. Totals sum the command-buffer durations for the first displayed drawable of each of 120 measured changes, excluding repeats. The p95 columns use per-run percentiles before taking the median. Work counts include one draw per step. All 1,920 measured updates and all 384 warmups reached the display in order. No submissions occurred in the last idle second.

**Latency remains open.** At 1080p and 120 Hz both launch orders regressed from enqueue to screen, by 4.77 and 2.76 ms at p95. At 4K and 120 Hz one order regressed by 4.85 ms and the other improved by 8.34 ms. Estimated missed refresh slots across all eight runs per build increased from 81 to 96. These gap estimates use the requested cadence, not physical scanout. All 16 windows missed the one-refresh latency target.

The Mac ran macOS 27.3.1 (26C91) on an M2 Max with the AGXMetalG14X driver 363.5.5. AppKit delivered scripted wheel events in a focused light window on the 3456 × 2234 built-in 120 Hz display at 2×. The 4K drawable extends beyond the display. Both builds used three synchronized drawables, the same scheduling policy, a 450 ms launch delay, 24 warmups and 2.5 seconds of observation after the last step. This measures Glassloom against the earlier Rust build. It does not compare SwiftUI latency or time a physical touch.

## When can the rows share glass?

The [read bounds](../../../../patches/glass_region.rs) now use the deepest mip that each qualifying circle actually samples. On an axis with uneven downsampling the calculation retains the larger filtering margin. Writes include the antialiasing fringe. These bounds apply only to standalone active Regular circles with the proven ray path. Continuous corners, shadows, special materials and groups keep their own bounds.

A later circle may write over an earlier circle's read area if both sample the same snapshot before either writes. The reverse dependency must keep its barrier. Every candidate for a strip merge needs disjoint writes, the same mip depth and no read of any earlier write. The planner still checks cost and preserves the ordering of individual passes. At 1080p a 4 px shift admits one copy in forward order and eight in reverse. At 12 px the counts switch.

[156 Metal comparisons](offscreen/circles.json) matched fresh ordered snapshots with identical UVs byte for byte. The eight centered grids stayed within one 8-bit level of an uncropped reference. The 1× grid now needs one copy instead of eight. The 1.5× grid uses eight, while the continuous-corner control uses twelve. For 1918 × 1078 and 3838 × 2158 both shapes retained eight. These scales were exercised in offscreen render targets. The live moving windows above ran at 2× only. The [transfer checks](offscreen/results.json) verified 41 margin cases and 192 paired draws. Use the isolated release windows for timing because other development checks ran during the pixel tests.

## Reproduce

Verify the archived traces, launch order and offscreen comparisons from the repository root.

```sh
study="$PWD/evidence/performance/metal/travel"
python3 "$study/check.py" "$study" --check-recorded
python3 scripts/transfer_report.py "$study/offscreen" --check-recorded
```

Run `./scripts/replay-metal target/travel --transfers-only` with Xcode, Rust, NumPy and Pillow for fresh pixels. The [live grader](check.py) also compares all 16 positions in the revised draw cycle to the archived offscreen transfers. For new timings on a matching Mac leave the foreground session undisturbed. The two binaries use the same [motion fixture](motion.patch) and [timing hooks](../idle-launch/probe.patch). The only source change between builds is the planner.

```sh
set -eu
study="$PWD/evidence/performance/metal/travel"
work="$(mktemp -d)"
mkdir "$work/repo"
git archive 3ecdaba48 Cargo.toml Cargo.lock LICENSE artwork build.rs crates patches ports reference rust-toolchain.toml scripts shaders src | tar xf - -C "$work/repo"
git show 56447d51c:patches/glass_region.rs > "$work/glass_region.rs"
(
  cd "$work/repo"
  export CARGO_TARGET_DIR="$work/cargo" CARGO_BUILD_BUILD_DIR="$work/cargo"
  export GLASS_DEPS_DIR="$PWD/.deps" CARGO_INCREMENTAL=0
  patch -p1 < "$study/../idle-launch/probe.patch"
  patch -p1 < "$study/motion.patch"
  for build in before after
  do
    if [ "$build" = after ]; then cp "$work/glass_region.rs" patches/; fi
    ./scripts/prepare
    cargo build --locked --release --features presentation-trace -j 9
    cp "$work/cargo/release/glassloom-probe" "$work/$build"
  done
  cargo clean --target-dir "$work/cargo"
)
python3 "$study/check.py" "$work/runs" --capture "$work/before" "$work/after"
```
