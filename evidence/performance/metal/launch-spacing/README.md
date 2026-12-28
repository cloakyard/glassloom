# Does the interval between launches affect the first wheel position?

In the [planner comparison](../plan/README.md), all six missing first positions occurred on the second launch of a pair. The probe started its clock at the first wheel event, leaving the time between processes unknown. This test runs the same release binary throughout and varies the time between closing one probe and starting the next.

## Results

**One immediate relaunch missed the first position.** All eight delayed launches showed it. The only miss came on the [first measured launch](live/01-0ms.json), 2.84 ms after the [prime](live/00-prime.json) returned. The GPU completed the first draw 2.12 ms after enqueue. Metal reported a zero presentation timestamp for that draw. Position 2 was the first visible change, 33.06 ms after the first enqueue.

| Requested delay | Observed gap in ms | Position 1 shown | Median time to first change in ms | Measured positions shown | Presentations per second |
| --- | ---: | ---: | ---: | ---: | ---: |
| Immediate | 2.26–4.93 | 7/8 | 24.69 | 960/960 | 112.22 |
| 1.5 seconds | 1,500.84–1,510.07 | 8/8 | 24.74 | 960/960 | 110.48 |

The [16 measured windows](live/results.json) showed 383 of 384 warmup positions. All 1,920 subsequent positions appeared in order, and each took longer than the 8.33 ms target from handler to presentation. No window submitted work during its final idle second. Presentation rates divide the 952 intervals per group by their combined duration, using positions 25 through 144 in each window.

The single loss coincides with both the immediate schedule and the first measured launch. A later gap of just 2.26 ms [preserved the first position](live/15-0ms.json). These results cannot isolate the effect of launch spacing or justify adding a delay. The first-position and cadence checks remain open.

## Method

On December 29, 2026, an Apple M2 Max ran macOS 27.3.1 (26C91) with Metal driver 363.5.5. The built-in 3456 × 2234 display supported 120 Hz at 2×. The focused windows used light Aqua with standard contrast and transparency. All 17 [capture receipts](live/captures.json) identify the same release probe, built from `b1a0616ad` with the moving-lens planner optimization before subsequent changes to the stationary loop.

The first launch establishes the preceding exit time. Its full trace and result are saved separately as the prime. Sixteen measured launches follow in four blocks, ABBA, BAAB, ABBA, BAAB. A starts as soon as the preceding trace has been checked and saved. B waits until at least 1,500 ms after the preceding launch returns. Each interval occurs eight times, twice at each position within a block.

The harness samples the host monotonic clock immediately before and after each blocking subprocess call. Each observed gap runs from one call's return to the next call's start. The gap includes the focus check, trace processing and scheduling overhead. The harness subtracts this work from the requested wait. It rejects an immediate launch delayed into the 1,500 ms condition. These times cannot determine exactly when the compositor removed a window or when the panel scanned out a frame.

Each window uses the [ordered wheel probe](../../../../src/frame_study.rs) with a 1920 × 1080 drawable, 24 independent controls and three synchronized drawables. The 450 ms in-app timer stays fixed. The probe enqueues scripted local AppKit wheel events at a requested 120 Hz. Keep the display focused and avoid streaming the window or running another foreground study.

The primary measure is whether **position 1** has a positive Metal presentation timestamp on any submission, including retries. Time to the first visible change starts at the first enqueue and can end at a later position. The [fixed-depth grader](../../../../scripts/ordered_depth.py) tracks all 24 warmup positions separately from the 120 subsequent changes. It checks ordering, GPU work, presentation callbacks and the final idle second. Reversed or tied distinct presentations invalidate timing. This small repeat measures a single Mac workload. Physical input, scanout and comparisons with SwiftUI remain separate.

## Reproduce

From the repository root, run the offline tests and regrade a saved capture with Python 3.10 or later.

```sh
study=evidence/performance/metal/launch-spacing
python3 -B "$study/test_spacing.py" -v
python3 -B "$study/check.py" "$study/live" --check-recorded
```

For a fresh capture on a Mac with a 120 Hz 2× display, use a new output directory. The harness records the probe and trace hashes, launch order, requested delays and process clock samples in `captures.json`. The per-launch measurements and the two group summaries go in `results.json`.

```sh
./scripts/prepare
cargo build --locked --release --features presentation-trace --bin glassloom-probe
python3 -B evidence/performance/metal/launch-spacing/check.py target/launch-spacing \
  --capture "${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
```
