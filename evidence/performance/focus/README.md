# Focus cleanup in desktop apps

The [desktop patch](../../../patches/gpui-0.2.2-focus-release.patch) queues a focus ID only when its last owning handle disappears. A clean effect checks one flag. A batch removes the queued slots and checks each window's current focus once. Weak handles cannot revive a zero reference count. Window callbacks run outside the registry locks. This patch applies to the pinned GPUI 0.2.2 runtime for macOS and Windows. The separate Linux workspace already queues retired handles.

## CPU time per app update

The [release probe](../../../examples/focus_cost.rs) ran on an Apple M2 Max with Rust 1.101.0 and macOS 27.3.1 (26C91) on December 29, 2026. It held a fixed number of focus handles and cloned and dropped one live handle in every update. The other cases added 16 deferred callbacks, created and dropped one temporary handle, or created and dropped 24. Each timing includes GPUI's effect processing. No window was drawn during a timed loop.

[All 40 measurements](results.json) are in nanoseconds per update. Each launch timed nine batches after one warmup batch. The table uses the median of four launch medians per build, with both launch orders represented twice. Each batch contained 1,000 updates, reduced to 100 for 16 callbacks with 1,000 or more handles.

| Live handles, no windows | Update before → after | With 16 callbacks | Release one | Release 24 |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 46.52 → 45.23 | 362.29 → 266.75 | 69.71 → 74.19 | 660.10 → 717.62 |
| 24 | 48.19 → 45.12 | 389.71 → 266.50 | 73.40 → 75.00 | 659.54 → 716.92 |
| 256 | 163.62 → 45.00 | 2,474.54 → 265.71 | 190.92 → 74.17 | 766.67 → 717.85 |
| 1,000 | 608.90 → 45.10 | 10,068.96 → 321.67 | 634.31 → 74.04 | 1,204.04 → 717.25 |
| 4,096 | 2,587.85 → 45.48 | 43,202.08 → 321.25 | 2,605.23 → 74.15 | 3,213.81 → 716.46 |

With only one or 24 retained handles, releasing 24 temporaries cost about 58 ns more. The extra queue work outweighed a very short scan. At 256 handles and above, the revised version was faster in all four launch pairs for every case.

Each launch then opened two hidden windows with one focused target each and repeated the sweep in the same process. The old registry still had to scan its previous peak of roughly 4,096 slots even after the number of extra handles fell to one. The corresponding update measured 2,543.46 → 45.06 ns. This second sweep combines window count and prior capacity. It cannot isolate the cost of adding windows.

Every launch separately checked the last owner dropping on a background thread, a surviving clone, two-window blur and refocus, a batch released after moving focus, and 512 concurrent retirements followed by slot reuse. Hidden windows exercise GPUI focus routing. They do not establish VoiceOver speech, keyboard latency or Windows runtime behavior.

## Presentation with 24 buttons

Two paired studies on the same Mac used the same two release binaries. Each launched 16 foreground windows in sequence. Every window drew 24 glass buttons over a moving photograph, with standard triple buffering. The 1920 × 1080 scene used 24 independent lenses and the 3840 × 2160 scene shared a lens across each row of eight buttons. The built-in display measured 3456 × 2234 pixels at 2× and supported up to 120 Hz. The edges of the 4K drawable extended beyond the display.

Both studies presented all 1,920 measured updates apiece and submitted nothing in 32 one-second idle intervals combined. Each window had 24 warmup updates and 120 measured updates. Each timing below is the median of four window p95 values per build, two per size with both launch orders. Missed slots estimate gaps relative to the requested cadence. They can occur even when every update eventually appears.

| Study | Requested | Update to presentation p95, ms before → after | Estimated missed slots before → after |
| --- | ---: | ---: | ---: |
| [First](metal/results.json) | 60 Hz | 29.094 → 34.144 | 53 → 64 |
| First | 120 Hz | 44.671 → 44.543 | 28 → 24 |
| [Repeat](repeat/results.json) | 60 Hz | 29.050 → 29.057 | 75 → 81 |
| Repeat | 120 Hz | 44.689 → 40.653 | 19 → 9 |

The 60 Hz slowdown in the first study did not repeat, though estimated missed slots increased in both. In the 4K shared scene at 120 Hz, whichever build ran first in a pair had lower p95 in all four pairs. The median window p95 across those pairs was 39.075 → 38.978 ms. GPU p95 measured 1.790 → 1.808 ms. The median of each window's median time from GPU completion to presentation was 29.908 → 29.660 ms. The small difference between builds does not establish an improvement in visible motion.

All 32 windows missed the 16.67 or 8.33 ms p95 budget. The study measured scheduled scene updates through Metal presentation callbacks. It excludes input hardware and physical display scanout. It cannot establish a speed advantage over SwiftUI or performance on another operating system.

## Reproduce the comparison

Run the archive checks from the project root with Python 3.10 or later. They check sample counts, launch order, build identities and the recorded measurements. A successful replay can reproduce a missed frame budget.

```sh
python3 -m unittest scripts.test_focus_cost
python3 scripts/verify-focus-cost.py --check-recorded
python3 scripts/verify-focus-metal.py evidence/performance/focus/metal --check-recorded
python3 scripts/verify-focus-metal.py evidence/performance/focus/repeat --check-recorded
```

To collect new measurements, use a Mac with the [development tools](../../../docs/integration.md) and a 2× display. The following builds the earlier runtime with the same example, then applies only the focus change. Keep the probe windows in front and avoid moving the pointer during the runs.

```sh
set -eu
work=$(mktemp -d)
mkdir "$work/repo"
git archive cc5bda764 Cargo.lock Cargo.toml LICENSE build.rs rust-toolchain.toml \
    src crates reference scripts patches 'ports/*.steps' ports/windows/renderer \
    shaders artwork examples | tar xf - -C "$work/repo"
git archive d20148414 examples/focus_cost.rs | tar xf - -C "$work/repo"
git archive d20148414 scripts/prepare patches/gpui-0.2.2-focus-release.patch > "$work/after.tar"
(
    cd "$work/repo"
    export GLASS_DEPS_DIR="$PWD/.deps" CARGO_TARGET_DIR="$work/cargo" CARGO_INCREMENTAL=0
    for build in before after; do
        if [ "$build" = after ]; then tar xf "$work/after.tar"; fi
        ./scripts/prepare
        cargo build --locked --release -p glassloom-probe --features presentation-trace \
            --example focus_cost --bin glassloom-probe
        cp "$CARGO_TARGET_DIR/release/examples/focus_cost" "$work/$build-focus"
        cp "$CARGO_TARGET_DIR/release/glassloom-probe" "$work/$build-frame"
    done
    cargo clean --target-dir "$CARGO_TARGET_DIR"
)
python3 scripts/verify-focus-cost.py --folder "$work/results" \
    --capture "$work/before-focus" "$work/after-focus"
for study in metal repeat; do
    python3 scripts/verify-focus-metal.py "$work/results/$study" \
        --capture "$work/before-frame" "$work/after-frame"
done
echo "$work/results"
```
