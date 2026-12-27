# Ordered input with two or three Metal drawables

A 120 Hz window with enough GPU headroom can benefit from two drawables. In the 4K runs the shorter queue saved about one 120 Hz refresh between enqueue and display in both orders, for both layouts. Keep three by default. At 60 Hz the shorter queue roughly doubled the number of long intervals, and the forward 1080p shared run showed the cost of waiting in the event queue.

## What changed

The 32 runs comparing depth all used the same GPUI display link, ordered wake, short input guard and receipt for the most recently shown scene. All kept display synchronization enabled. Only the maximum drawable count changed within a pair. This differs from [earlier buffering tests](../../../../docs/research.md#metal-buffering) that did not exercise the waking input path.

Each row pools eight windows. Timings are medians of the eight trial p95s in milliseconds. Latency ends at the first positive Metal presentation timestamp for each requested position. The clock starts either when the local wheel event was enqueued or when the app handled it. Counts of missed slots are estimates based on the time between first presentations and the requested rate on a variable-refresh screen.

| Rate | Drawables | Shown | Enqueue to display | Update to display | Wait for drawable | GPU end to display | Estimated missed slots |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 120 Hz | 3 | 960/960 | 48.820 | 40.495 | 8.008 | 30.421 | 7 |
| 120 Hz | 2 | 960/960 | 40.427 | 32.198 | 8.105 | 21.779 | 1 |
| 60 Hz | 3 | 960/960 | 29.076 | 28.936 | 0.148 | 24.662 | 82 |
| 60 Hz | 2 | 960/960 | 28.709 | 28.550 | 0.129 | 24.362 | 169 |

All eight 120 Hz comparisons improved from the update clock and seven improved from enqueue. In the exception, [three drawables](forward-1920-shared-120-3-default.json) took 37.430 ms from enqueue and [two](forward-1920-shared-120-2-default.json) took 40.608 ms. The latter spent more time waiting for the handler. Looking only at time after the handler would hide that regression. The p95 stages overlap and cannot be added. **Every measured update in these 32 runs exceeded the one-refresh target.** All 32 windows were idle in the last second.

## Other presentation experiments

In 16 additional 1080p runs with 24 individual lenses, three drawables and both launch orders, the probe changed how it presented the image. Waiting until the command buffer was scheduled and requesting presentation at the current host time each preserved every measured update. Neither approach met the latency target. Presenting within a Core Animation transaction skipped six drawables at 120 Hz. Forcing an immediate transaction flush skipped 39 and produced ten pairs of different steps with the same presentation timestamp. The [report](results.json) excludes ambiguous timing measurements and keeps the missing positions and tied steps. These experimental paths remain outside the product.

## Reproduce

One optimized 0.3.0-dev.1 probe ran on December 27, 2026 on an Apple M2 Max, macOS 27.3.1 (26C91), Metal driver 363.5.5. The foreground window was 2× light Aqua with standard transparency and contrast on a 3456 × 2234 display rated for 120 Hz. A 3840 × 2160 drawable extends beyond that display. Each window moved a photo under 24 controls, either 24 lenses or three shared rows. After 24 warm-up events each window recorded 120 changes and 2.5 seconds of idle. These measurements exclude physical input and panel scanout.

Regrade the [48 traces and receipts](captures.json) from the repository root.

```sh
python3 scripts/ordered_depth.py evidence/performance/metal/ordered-depth --check-recorded
```

For a new capture, set `study` to the absolute path to this directory and `grader` to the absolute path to the current `scripts/ordered_depth.py`. Use a disposable checkout at `90ad65732`. This [instrumentation patch](probe.patch) modifies the prepared GPUI tree as well as the probe. Apply it after preparation and do not reuse the checkout for application builds. Leave the Mac idle during capture.

```sh
./scripts/prepare
git apply "$study/probe.patch"
cargo build --release --locked --features presentation-trace
python3 "$grader" target/ordered-depth --capture "${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
```
