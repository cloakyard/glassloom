# Ordered input after a pause

The first requested position after a 1.5-second pause appeared in **0 of 8 windows before and 8 of 8 after**. Median time from the next wheel enqueue to the first new Metal presentation fell from 62.32 to 28.89 ms. At 120 Hz the earlier build lost positions 121–124 every time. At 60 Hz it lost 121 and 122. Metal reported a skipped presentation for each of those positions. The [paired runs](results.json) show the same recovery in both layouts and both launch orders.

The [scheduler](../../../../../patches/glass_pacing.rs) now allows one idle refresh 900 ms after an ordered draw. It uses GPUI’s existing one-second window and starts no timer. A new scene cancels the previous opportunity. Earlier presentation confirmation still suppresses continuous repeats.

| Requested rate | Build | Measured positions shown | First change after 1.5 s, ms | Queue to screen p95, ms | GPU time, ms |
| --- | --- | ---: | ---: | ---: | ---: |
| 120 Hz | Before | 464/480 | 62.33 | 37.21 | 679.32 |
| 120 Hz | After | 480/480 | 28.96 | 37.00 | 695.51 |
| 60 Hz | Before | 472/480 | 62.29 | 29.06 | 656.41 |
| 60 Hz | After | 480/480 | 24.34 | 29.06 | 673.55 |

Each row covers four windows. First change and p95 are medians of the four window measurements. The p95 includes only visible positions. GPU time sums all submissions after 24 warm-up positions per window, including repeats. All warm-up positions appeared. Both builds showed the first position in all 32 shorter returns after 125, 250, 500 and 750 ms. Neither build lost a callback, reversed presentation order or submitted a drawable in the final idle second.

The cost was one late draw during each long hold and one after each final event. These 16 draws took 18.96 ms of GPU time. Across the entire measured sequence GPU time rose 2.5%, from 1,335.73 to 1,369.06 ms. All 16 windows missed the single-refresh latency budget. This experiment measures recovery after a pause. It does not establish a general frame-rate gain, physical pointer latency, power consumption or performance against SwiftUI.

## Reproduce

On December 27, 2026 the Apple M2 Max ran macOS 27.3.1 (26C91) with Xcode 27.3 and Rust 1.101.0. The [pause driver](../resumes.patch) sent local AppKit wheel events in a focused light window with 2× backing and three synchronized Metal drawables. Each handler requested an ordered frame. The built-in panel reported 3456 × 2234 with a 120 Hz maximum. The 3840 × 2160 window extended past the panel. The 1920 × 1080 window drew 24 independent lenses. The larger window used three backdrops for 24 controls. Each build ran at both requested rates in both layouts, then again in reverse workload and launch order.

Use a disposable checkout at `3087562e2` and a fresh target directory. Set `study` to the absolute path of this evidence directory in the current checkout. The only difference between the two optimized builds is the ordered refresh. Both include the same diagnostic pause driver.

```sh
git apply --unidiff-zero "$study/../resumes.patch"
./scripts/prepare
cargo build --locked --release --features presentation-trace
cp target/release/glassloom-probe target/before
git apply "$study/ordered.patch"
./scripts/prepare
cargo build --locked --release --features presentation-trace
cp target/release/glassloom-probe target/after
```

From the current checkout, use the two saved probe paths and keep the Mac quiet while the 16 windows run. Regrade the [recorded traces](captures.json) on any host with Python 3.10 or later.

```sh
python3 scripts/idle_frames.py target/ordered-returns --ordered-resumes --capture "$before" "$after"
python3 scripts/idle_frames.py evidence/performance/metal/idle/ordered --ordered-resumes --check-recorded
```
