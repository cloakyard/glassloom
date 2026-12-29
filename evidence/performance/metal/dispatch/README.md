# Where a wheel event waited

Keep three synchronized drawables as the default. Two separate delays showed up in [196 recorded windows](results.json). The earlier 1080p regression involved time spent waiting for the preceding draw before handling an event. The lost movement after a pause happened after the handler had already run. Waiting for presentation feedback to recover that movement would have been too late.

## The 1080p regression

These [shared-row traces](../ordered-depth/README.md) used 120 Hz input. Each row covers 120 measured updates in one launch. The overlap column bounds the p95 time that an event was pending while the previous scene waited for a drawable.

| Launch | Drawables | Enqueues before prior encode finished | Wait overlap p95, ms | Dispatch p95, ms | Enqueue to display p95, ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Forward | 3 | 0 | 0 | 0.163 | 37.430 |
| Forward | 2 | 120 | 8.217–8.226 | 9.412 | 40.608 |
| Reverse | 2 | 0 | 0 | 0.144 | 32.257 |
| Reverse | 3 | 0 | 0 | 0.145 | 37.470 |

The [slowest dispatch](../ordered-depth/forward-1920-shared-120-2-default.json) was step 34. Its event spent 15.565 ms in the queue, including 14.591–14.600 ms overlapping step 33's drawable wait. Only 0.066 ms elapsed between the previous encode stamp and the handler. The 7.320 ms drawable wait recorded for step 34 itself began **after** that handler. Adding it to the earlier wait would mix two updates.

The [startup comparison](../startup/README.md#isolating-startup) used the same instrumented executable in both arms. At 120 Hz, 720 of 960 measured dispatches in the previous arm took at least half a period, in six windows. At least 713 of those dispatches overlapped the preceding wait by half a period. With startup confirmation enabled, none of the 960 dispatches crossed that threshold. That arm missed one warmup position. In the later [fixed-depth run](../fixed-depth/README.md), none of 1,920 measured 120 Hz inputs arrived before the previous encode stamp, even though 804 draws themselves waited at least half a period. That run also missed a warmup position.

## Why the skipped restart needs a different test

The [pause and restart study](../queue-timing/README.md) kept the drawable limit fixed per launch. All 32 first events after the pause arrived after the prior encode. In every window, step 73's GPU completion callback arrived before step 74 entered the queue, while its presentation callback arrived after step 74 entered the queue.

| Requested rate | Step 73 shown | GPU completion callback to next enqueue, median ms | Next enqueue to presentation callback, median ms | Step 74 GPU finished before callback 73 |
| --- | ---: | ---: | ---: | ---: |
| 120 Hz | 15/16 | 6.576 | 11.388 | 16/16 |
| 60 Hz | 16/16 | 14.102 | 3.487 | 5/16 |

On the [skipped step](../queue-timing/live/reverse-1920-travel-shared-120-2-restart.json), the completion callback preceded the next enqueue by 5.321 ms. The first presentation callback reported a zero timestamp 19.539 ms after the next enqueue and 13.320 ms after the next GPU draw finished. An ordered recovery cannot simply redraw position 73 upon that report. Position 74 was already submitted. GPU completion by itself cannot distinguish a skip from a successful presentation.

For the next live trial, keep the input schedule fixed and record display callback entry and intended presentation time alongside the two callbacks. Compare first draws with and without a second animation. Require all 144 positions in order, including warmup and the first change after the pause. Check both event cadence and presentation cadence. Deferring the input producer can hide the time an event would have spent waiting. Preserve the existing [idle check](../queue-timing/README.md#method-and-limits).

## Delay remaining after GPU completion

For every measured position with a positive presentation timestamp at 120 Hz, the interval from GPU completion to presentation alone exceeded 8⅓ ms. This also held when the drawable wait took less than half a period. Counts below exclude lost positions from timing and retain them in the requested count.

| Input | Rate | Shown / requested | Post-GPU delay above one period | Of those, short drawable wait |
| --- | ---: | ---: | ---: | ---: |
| Wheel | 120 Hz | 9,599 / 9,600 | 9,599 | 4,751 |
| Animation | 120 Hz | 3,600 / 3,600 | 3,600 | 2,603 |
| Wheel | 60 Hz | 9,600 / 9,600 | 8,536 | 8,534 |
| Animation | 60 Hz | 720 / 720 | 680 | 679 |

These counts describe separate experiments on one Apple M2 Max with macOS 27.3.1 (26C91), 2× Aqua, normal contrast and transparency and a 3456 × 2234 built-in 120 Hz display. The 4K drawable exceeded the panel width. The wheel probes dispatched local AppKit events. The [display-start](../startup-grace/display/README.md) and [pressure](../animation-pressure/README.md) probes animated without input. Neither measures physical touch, wheel hardware or panel scanout. The experiments differ in scene, policy and launch order. They cannot establish a speed advantage or explain compositor behavior. Both latency targets remain open.

## Recheck and inspect

The [grader](check.py) reproduces each study's original results and verifies its receipts before selecting ordinary synchronized presentation. It counts the first positive presentation of each position once and excludes steps 1–24 from timing. The [inspector](../../../../scripts/presentation_trace.py) keeps skipped and recovered positions visible when sorting by dispatch.

For an event enqueued after the preceding handler, let *W* be that scene's final drawable wait and *E* the time between its handler and this enqueue. At least max(0, *W* − *E*) of the wait overlaps this dispatch. At most the smaller of *W* and the remaining time through the previous encode can overlap. When available, the acquisition hook supplies an earlier upper bound. This is temporal overlap. The clock data do not establish why AppKit dispatched an event at a given time.

```sh
d=evidence/performance/metal
python3 "$d/dispatch/check.py"
python3 -m unittest scripts.test_presentation_trace
python3 scripts/presentation_trace.py "$d/ordered-depth/forward-1920-shared-120-2-default.json" --dispatch
python3 scripts/presentation_trace.py "$d/queue-timing/live/reverse-1920-travel-shared-120-2-restart.json" --step 73
```
