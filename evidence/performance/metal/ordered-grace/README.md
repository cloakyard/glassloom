# Waiting for ordered Metal frames

On this Mac, waiting one more display tick while the first presentation was still pending eliminated **25 duplicate draws in 48 windows**. Total submissions fell from 3,511 to 3,486 (0.71%). The change did **not** bring end-to-end latency within a refresh interval.

## What changed

With ordered input and a pending presentation receipt, the Mac scheduler can now defer an unchanged speculative repeat for three opportunities during active input. A reported skip can still trigger a retry on the second opportunity. The animation allowance stays at two. After 50 ms without input the ordinary two-opportunity fallback still applies. New input, explicit requests and dirty views retain priority.

We compared the release probes built before and after [the scheduler change](../../../../patches/glass_pacing.rs) on an M2 Max with macOS 27.3.1, a 2× built-in 120 Hz display and the standard three-drawable configuration. The 3840 × 2160 window exceeds the 3456 × 2234 screen. The recordings establish timings for submitted surfaces, not a full-screen 4K display measurement.

Each series used two launch orders, 1920 × 1080 and 3840 × 2160 windows, and 60 and 120 Hz wheel input. Each window moved 24 independent circular lenses over a photograph, with 24 warmup steps and 120 scored steps. Both builds had to perform identical transfers at each position. All 5,760 scored updates appeared in order. GPU execution alone never exceeded one input interval. Enqueue to first display exceeded one interval on all 5,760.

| Series | Duplicates before | Duplicates after | Measured updates across builds |
| --- | ---: | ---: | ---: |
| [Continuous](live-counts.json) | 7 | 0 | 1,920 |
| [Independent repeat](repeat-counts.json) | 8 | 1 | 1,920 |
| [Pause at step 72](pause-counts.json) | 12 | 1 | 1,920 |

Duplicate counts include warmup. We counted only extra submissions of a step that already had a successful attempt, separating retries and scheduled late refreshes. GPU execution summed over duplicates fell from 17.1083 to 1.3095 ms. Fifteen duplicates began with newer input queued before the change, zero after it. Both builds retained all 28 late refreshes, with no submissions in the final idle second. No skipped step required a rescue in these live runs. The skip paths are covered by the scheduler unit tests.

## Display latency

Median of the four continuous launch p95s per cell, in milliseconds from enqueue to first presentation. Each [individual p95](summary.json) is retained. The pending histogram counts distinct prior steps awaiting their first display at enqueue time. It cannot measure drawable occupancy.

| Window | Input | Before | After |
| --- | ---: | ---: | ---: |
| 1080p | 60 Hz | 29.033 | 28.768 |
| 1080p | 120 Hz | 46.690 | 47.000 |
| 4K | 60 Hz | 28.748 | 28.723 |
| 4K | 120 Hz | 40.189 | 40.283 |

The first movement after the pause appeared in all 16 windows. Median enqueue-to-screen times for that movement went from 24.592 to 24.848 ms after 420 ms at 120 Hz and from 25.799 to 28.083 ms after 1,500 ms at 60 Hz. These four-launch samples don't establish an improvement in responsiveness. The separate [GPU timing fixture](timing.txt) measures command buffers only.

## Separate refresh-rate experiment

In 32 more windows we compared the updated scheduler with a [probe-only request](rate.patch) for the screen maximum during active movement. We stopped the extra display link at update 144. It delivered 2,753 callbacks. All 3,840 scored updates were ordered. At 120 Hz input, the median launch p95 went from 40.255 to 40.201 ms at 1080p and from 40.421 to 37.444 ms at 4K. Both 60 Hz medians increased. The direction depended on launch order and the extra callbacks have a cost. The runtime does not request this rate. See the [first run](rate-counts.json) and [repeat](confirm-counts.json).

## Reproduce

From the checkout root, regrade all 80 saved windows or inspect one trace.

```sh
d=evidence/performance/metal/ordered-grace
python3 "$d/summary.py" --check-recorded
python3 scripts/presentation_trace.py "$d/live/forward-1920-independent-60-before.json" --repeats
```

For a fresh comparison, run `./scripts/prepare` and build `cargo build --locked --release -p glassloom-probe --features presentation-trace --bin glassloom-probe` in separate checkouts before and after the scheduler change. Keep windows foregrounded. Use fresh output directories. For the optional rate study, apply `rate.patch` only to a separate copy of the updated probe and build it the same way.

```sh
python3 evidence/performance/metal/travel/check.py target/live --same-plan --capture "$before" "$after"
python3 "$d/check.py" target/pause --capture "$before" "$after"
python3 "$d/check.py" target/rate --hint --capture "$after" "$rate_probe"
python3 scripts/ordered_repeats.py target/live
```

## Mac control motion

The [slider and switch recorder](../../../../reference/interaction/ControlRecording.swift) now moves the window to the visible left edge and checks both focus and visibility before and after the replay. A rejected centered run had 44 callbacks and no thumb movement. The same failure occurred on the original build. AppKit reported a fully covered key window, so GPUI correctly suspended its display link. We excluded those recordings and kept the requirement for exactly 45 edits, including the second press at the rounded position.

Each new series used light and dark appearances, two launch orders and 20 windows. All 32 Glassloom windows delivered 45 edits each and ended at the center with no stale thumb. All 1,040 commanded half-step crossings were visible across the 40 recordings. These times measure the first recorded crossing of each midpoint, including any intentional easing. They cannot establish a general rendering speed advantage over SwiftUI.

| Series | Slider | Median of run medians | Mean travel error vs SwiftUI | Mean width error |
| --- | --- | ---: | ---: | ---: |
| [Direct input](slider/results.json) | SwiftUI | 21.25 ms | — | — |
| Direct input | Standard three drawables | 12.80 ms | 4.744 pt | 0.389 pt |
| [Travel](travel-rows/results.json) | SwiftUI | 19.20 ms | — | — |
| Travel | Direct, three drawables | 13.94 ms | 5.037 pt | 0.405 pt |
| Travel | Smooth, three drawables | 13.79 ms | 3.495 pt | 0.393 pt |
| Travel | Smooth, two drawables | 23.57 ms | 5.501 pt | 0.375 pt |

Within the travel comparison, smooth tracking with three drawables reduced mean position error by 30.6% and produced 146 intermediate positions in 166 sampled frames. SwiftUI had 150 in 173. The two-drawable result needs more work. These measurements did not change either default. The [switch replay](switch.json) also passed all six interruption cases per appearance for SwiftUI and Glassloom, including Escape, disabling and removal while held. The saved switch file is a summary.

### Faster local grading

Run `scripts/compare-slider-motion --tracking --rows` or `scripts/compare-slider-motion --travel --rows`. Each takes a fresh capture and writes a new `rows/` archive beside the original recordings. It stores the measured RGB line from every frame, the complete event timeline and an independent final still. Omit `--rows` for full-frame review. The following commands work offline with NumPy and Pillow.

```sh
d=evidence/performance/metal/ordered-grace
python3 scripts/verify-slider-tracking.py "$d/slider" --check-recorded
python3 scripts/verify-slider-travel.py "$d/travel-rows" --check-recorded
```

On this Mac, two row-only grades of the same 20 raw tracking recordings took 0.735 and 0.843 seconds around a 44.876-second full grade. Each process started with fresh outputs. Both row archives occupied 1,020,078 bytes compared with 9,838,018 for full crops and their indices, excluding the original raw files. The JSON reports matched byte for byte. This saves local analysis time only. Capture duration and app performance are unchanged.
