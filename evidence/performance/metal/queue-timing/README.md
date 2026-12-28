# What delayed the first movement after a pause?

**Keep three synchronized drawables as the default.** The first movement appeared in all 16 windows with three drawables and 15 of 16 with two. The shorter queue reduced the median 120 Hz presentation p95 by 3.71 ms but missed an entire position. At 60 Hz it gave no consistent latency benefit.

## Where the time went

Each row covers eight windows. Times are medians of the per-window p95s in milliseconds. Only visible positions contribute to these timing columns. The percentiles describe different events and cannot be added to reconstruct a single frame.

| Input | Drawables | Shown | Enqueue to presentation | Wait for drawable | GPU execution | GPU end to presentation | Presentation to callback |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 120 Hz | 3 | 960 / 960 | 35.68 | 1.78 | 1.83 | 28.73 | 0.48 |
| 120 Hz | 2 | 959 / 960 | 31.98 | 7.44 | 1.85 | 22.71 | 0.47 |
| 60 Hz | 3 | 960 / 960 | 28.18 | 0.15 | 1.65 | 24.71 | 0.53 |
| 60 Hz | 2 | 960 / 960 | 28.36 | 0.14 | 1.59 | 24.33 | 0.52 |

At 120 Hz, two or more older positions appeared between GPU completion and first presentation for 898 of 960 updates with three drawables and 888 of 959 with two. None of those intervening presentations repeated an already visible position. These timestamps show that older positions were still reaching the display after rendering finished. They cannot measure physical scanout or the number of occupied queue slots.

In the [missed restart](live/reverse-1920-travel-shared-120-2-restart.json), the GPU finished position 73 just 4.310 ms after enqueue. Position 74 entered the queue at 9.873 ms. At 29.412 ms the callback for position 73 returned a zero presentation time. The first change was position 74 at 37.340 ms. Rendering had already finished before the next input, and a retry triggered by that callback would have been late. A separate [preliminary run](smoke.json) also skipped 73 in the same configuration, with the first change at 45.707 ms. It is excluded from the balanced sample.

## Method and limits

The [32 runs](live/results.json) used a single [release binary](live/captures.json) on Apple M2 Max, macOS 27.3.1 (26C91), Aqua, standard contrast and transparency, built-in 3456 × 2234 display at 2× with a 120 Hz maximum. The 3840 × 2160 render extends beyond the screen. There was no window recording. The [prior recording study](../window-restart/README.md) used a different probe and included window samples.

Each foreground window received 72 programmatic AppKit wheel events, a 420 ms pause and 72 more events at the same requested rate. The 24 circular faces and labels travel one device pixel right per step while the photograph moves two left. Lenses sample individually or in three groups of eight. The study crosses both sampling modes, 1920 × 1080 and 3840 × 2160, 60 and 120 Hz, and fixed two and three drawables in forward and reverse launch order. The [grader](check.py) checks the copy counts and pixels across depths and rates for every width, grouping and movement phase. Each depth stays fixed for the whole launch.

All 4,608 inputs reached the application. All 768 warmup positions appeared. The first 24 in each window are excluded from the 3,840 measured positions. Every returning input counts. All 69 extra submissions occurred before the final idle second of their windows. At 120 Hz, presentation gaps of at least 12.5 ms occurred in 38 of 944 adjacent pairs at depth three and 26 of 943 at depth two. At 60 Hz, gaps of at least 20.83 ms occurred in 136 and 148 of 944 pairs respectively. The threshold allows half a tick of jitter at the panel maximum. Pairs spanning the pause or an absent position are excluded. The missing position is reported separately.

The extra callback clocks run only in the restart study. This measures synthetic input through Metal presentation on one Mac. Hardware event latency, physical 4K behavior and the cause of the skipped presentation remain open. Future comparisons should preserve every first position before changing the queue policy.

## Reproduce

From the repository root, inspect the saved failure and verify all 32 windows offline.

```sh
study=evidence/performance/metal/queue-timing
python3 scripts/presentation_trace.py "$study/live/reverse-1920-travel-shared-120-2-restart.json" --step 73
python3 "$study/check.py" "$study/live" --check-recorded
python3 -m unittest scripts.test_presentation_trace
```

For a live run, use a 2× Mac display with a 120 Hz maximum refresh rate. Leave the foreground windows active. The output directory must be unused.

```sh
./scripts/prepare
cargo build --release --locked --features presentation-trace --bin glassloom-probe
python3 evidence/performance/metal/queue-timing/check.py target/queue-restart --capture "${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
```
