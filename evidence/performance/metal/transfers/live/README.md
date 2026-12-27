# Metal backdrop copies and display timing

On December 27, 2026, the [display probe](../../../../../src/frame_study.rs)
moved one photograph under 24 stationary 48 pt controls on a MacBook Pro
with an Apple M2 Max. The [recorded conditions](results.json) include
macOS 27.3.1 (26C91), driver 363.5.5, the built-in 3456 × 2234 display at
2× and a maximum refresh rate of 120 Hz. The full 4K drawable extends
beyond the display. The foreground windows used light appearance,
synchronized triple buffering and standard motion.

## What changed

The release builds used `9abdc983e` before and `5f03e3e6a` after limiting
the copied rectangle to the samples a lens can read. Both used the older
frame queue. These revisions predate the new direct instance uploads.
Use the [integration instructions](../../../../../docs/integration.md#run-the-metal-study)
to build and regrade the study. The [capture order and file hashes](captures.json)
identify the exact binaries and traces.

Each run discarded 24 updates, measured 120 and checked the final second
of a 1.5 s pause for idle submissions. Each build ran once per workload
in each order. The second pass reversed both the workload sequence and the
build order. Each draw used eight independent copies or three shared rows.
The [summary](summary.json) checks copied pixel counts against the
[original offscreen study](../results.json) and [repeat](../repeat/results.json).
The aligned 3840 × 2160 workload is a control with unchanged copy sizes.

## Results

| Per-run p95 | Lower in both orders | Higher in both orders | Opposite directions |
| --- | ---: | ---: | ---: |
| GPU execution | 10 | 2 | 4 |
| Update to presentation | 3 | 1 | 12 |

| Requested | Build | Presented | Estimated missed slots | Idle submissions | Missing callbacks | Runs within latency budget |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 60 Hz | Before | 1,920/1,920 | 133 | 0 | 0 | 0/16 |
| 60 Hz | After | 1,920/1,920 | 165 | 0 | 0 | 0/16 |
| 120 Hz | Before | 1,920/1,920 | 0 | 0 | 0 | 0/16 |
| 120 Hz | After | 1,920/1,920 | 0 | 0 | 0 | 0/16 |

A long interval followed by a short one can miss a refresh slot while
still showing every update. At 120 Hz both builds delivered all the
updates and exceeded the 8.3 ms latency target. At 60 Hz both exceeded
16.7 ms. The [near-4K comparison](../../../../../docs/research.md#copying-only-the-pixels-a-lens-can-read)
shows why a GPU saving alone is insufficient to establish responsiveness.

## Where the time went

For each update, the [stage calculation](../../../../../scripts/buffering.py)
uses the first drawable to present it. Each cell below is the median of
16 per-run medians in milliseconds, rounded to three decimals. These
values summarize different frames and should not be added together.

| Request | Build | Update to encoded | Encoded to GPU start | GPU | GPU end to presentation |
| --- | --- | ---: | ---: | ---: | ---: |
| 60 Hz | Before | 2.591 | 0.742 | 1.644 | 22.539 |
| 60 Hz | After | 2.396 | 0.717 | 1.553 | 22.779 |
| 120 Hz | Before | 8.096 | 0.701 | 2.024 | 29.052 |
| 120 Hz | After | 8.119 | 0.670 | 1.927 | 29.245 |

The largest interval came after the GPU finished. At 120 Hz the revised
build also spent 6.505 ms waiting for a drawable within the first stage,
compared with 0.089 ms at 60 Hz. The timestamps locate the waits but do
not distinguish the compositor, synchronization policy and display queue.
The next comparison should vary scheduling while holding optics and
submission count constant.

## Limits

The study followed several Xcode simulator runs. The simulators had shut
down and the user was idle. The host's one-minute load average fell from
83.72 at launch to 5.41 late in the run. The two orders give a check on
timing variability, with only two observations per build per workload.
Repeat after the machine has settled. The clock starts at the scripted
update and ends at the Metal presentation timestamp. Physical input,
display scanout and SwiftUI view rendering are outside this measurement.
