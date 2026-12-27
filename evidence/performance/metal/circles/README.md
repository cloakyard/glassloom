# Sharing a backdrop across circular lenses

At 2×, Metal drew a grid of 24 independent Regular circles from **one snapshot instead of eight**. Each of the eight paired comparisons used less GPU time at p95. All 3,840 measured wheel updates reached the screen in order with zero submissions in the last idle second. **Presentation still missed the budget in all 32 runs.**

## Live Metal windows

The [ordered wheel traces](results.json) cover a light window on the built-in 3456 × 2234 display of an M2 Max Mac running macOS 27.3.1. A 3840 × 2160 drawable extends beyond that panel. The test moves the artwork under stationary controls. It uses scripted AppKit wheel events, three drawables, synchronized presentation and the usual 450 ms startup delay. Each launch has 24 warmups, 120 measured updates and a 2.5 s observation after the last input. Both workload and binary order reverse for the second pass.

Each timing is the median of **four run-level p95s** for the indicated size, layout and build, with two runs targeting 60 Hz and two targeting 120 Hz. The GPU column uses the command buffer of the first presentation of each new scene. The screen column starts at wheel enqueue. Pixel counts refer to base-level transfers per draw.

| Drawable and layout | Copies | Pixels | GPU p95 in ms | Queue to screen p95 in ms |
| --- | ---: | ---: | ---: | ---: |
| 1920 × 1080, independent | 8 → 1 | 884,736 → 552,960 | 1.808 → 0.647 | 38.644 → 38.859 |
| 3840 × 2160, independent | 8 → 1 | 811,008 → 476,160 | 2.125 → 1.328 | 32.396 → 32.473 |
| 1920 × 1080, shared rows | 3 → 3 | 1,575,936 → 1,492,992 | 1.316 → 1.232 | 38.592 → 38.779 |
| 3840 × 2160, shared rows | 3 → 3 | 1,400,832 → 1,234,944 | 1.905 → 1.949 | 33.247 → 29.106 |

Shared rows still draw three groups of eight. Their 4K GPU times varied by launch order, with a small increase in the aggregate. At 4K and 120 Hz the independent grid’s queue-to-screen p95 moved from 43.776 to 35.879 ms in one order and from 35.781 to 37.412 ms in the other. The updated grid still spent 24.833–39.313 ms at p95 between GPU completion and presentation across sizes and rates. These runs establish a GPU saving for the tested grid. They leave presentation, touch latency and performance relative to SwiftUI open.

## Pixel checks

The [planner](../../../../patches/glass_region.rs) trims the source transfer on each aligned axis using the displacement bound, half a filter texel and a pixel for rounding. The Metal circular path can also narrow which earlier writes a lens might sample. At Regular strength with a full-radius bend the displaced central ray stays within 60% of the radius. The planner adds frost and filter coverage and rounds out to whole mip blocks. A second pass joins adjacent independent strips only if neither the allocated area nor the transfer area increases.

[43 ordered comparisons](offscreen/circles.json) preserved every RGB value against a fresh snapshot before each draw using the same texture coordinates. Five grid comparisons against full-drawable snapshots also test the choice of texture origin. The largest difference was one 8-bit level. Offsets and spacing matter. A four-pixel shift in the 1080p stress case needed eight passes. So did continuous corners, a 1× grid and the grid with both axes unaligned. Clipping, mixed barriers, fractional blur and reversed order have separate cases.

[41 margin cases](offscreen/margins.json) check for stale pixels across aligned and odd dimensions, including mip levels zero through four. All [192 paired transfers](offscreen/results.json) matched. These offscreen pairs compare trimmed and untrimmed copies within the revised planner, using continuous corners or shared groups. Other checks ran concurrently, so use the isolated live release builds above for performance. The [four debug windows](offscreen/window.json) check actual GPUI submissions against the two different shapes.

## Reproduce

Run from the repository root. The existing reports can be checked without a GPU.

```sh
study="$PWD/evidence/performance/metal/circles"
python3 "$study/check.py" "$study" --check-recorded
python3 scripts/transfer_report.py "$study/offscreen" --check-recorded
python3 scripts/metal-window.py "$study/offscreen"
```

For a fresh pixel check on a Mac with Xcode, Rust, Pillow and NumPy, run `./scripts/replay-metal target/circles` followed by `python3 scripts/metal-window.py target/circles --capture target/debug/glassloom-probe`. For the paired transfer study run `./scripts/replay-metal target/paired --transfers-only` and `python3 scripts/transfer_report.py target/paired`.

To repeat just the 32 release windows, reserve the foreground session until both orders finish. The [probe instrumentation](../idle-launch/probe.patch) is identical in both binaries. Only the planner, patch and installation script change from the baseline. The later button and lockfile changes are excluded from this comparison.

```sh
set -eu
study="$PWD/evidence/performance/metal/circles"
work="$(mktemp -d)"
mkdir "$work/repo"
git archive 47fd59363 Cargo.toml Cargo.lock LICENSE artwork build.rs crates patches ports reference rust-toolchain.toml scripts shaders src | tar xf - -C "$work/repo"
git archive 7d97c23d0 scripts/prepare patches/glass_region.rs patches/gpui-0.2.2-metal-circle-reads.patch > "$work/change.tar"
(
  cd "$work/repo"
  export CARGO_TARGET_DIR="$work/cargo" CARGO_BUILD_BUILD_DIR="$work/cargo"
  export GLASS_DEPS_DIR="$PWD/.deps" CARGO_INCREMENTAL=0
  patch -p1 < "$study/../idle-launch/probe.patch"
  for build in before after
  do
    if [ "$build" = after ]; then tar xf "$work/change.tar"; fi
    ./scripts/prepare
    cargo build --locked --release --features presentation-trace -j 10
    cp "$work/cargo/release/glassloom-probe" "$work/$build"
  done
  cargo clean --target-dir "$work/cargo"
)
python3 "$study/check.py" "$work/runs" --capture "$work/before" "$work/after"
```
