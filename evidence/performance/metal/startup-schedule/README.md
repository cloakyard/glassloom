# Which Metal frames were repeated at startup?

**All 31 extra draws at 60 Hz followed the startup retry branch.** Each original and each repeat reached the display. In the [earlier study](../deadlines/README.md), 33 repeats fell in a similar group of positions, but the trace did not record the scheduler decision. This new run establishes the reason on the new draws only.

On December 29, 2026, the release probe with the [schedule hook](../../../../reference/FrameTrace.m) at `b87a1c654` ran 12 windows on an Apple M2 Max, macOS 27.3.1 (26C91), driver 363.5.5, 3456 × 2234 built-in 120 Hz display, 2×, Aqua, standard contrast and transparency. GPUI animated a photograph beneath 24 controls without pointer or wheel input. Independent and opaque controls ran at 1920 × 1080. Shared rows ran at 3840 × 2160, wider than the panel. Each workload and rate ran in both launch orders, synchronized with three drawables.

| Requested rate | Windows | Original draws in 900–1000 ms reserve | Extra draws during warmup | Extra draws after warmup | GPU work on extra draws |
| --- | ---: | ---: | ---: | ---: | ---: |
| 60 Hz | 6 | 36 | 3 | 28 | 16.478 ms |
| 120 Hz | 6 | 71 | 0 | 1 | 0.140 ms |

The [results](results.json) retain each extra draw, the branch and decision age of its original, whether the scheduler requested a receipt on either draw and whether Metal actually displayed each. GPUI recorded no input on any of the 1,760 drawable submissions. In all 32 repeated pairs, only the second draw requested a scheduler receipt. The independent measurement hook observed both presentations. All 288 warmup and 1,440 measured positions appeared in order. All measured updates exceeded one requested interval from update to display. No window submitted work during the final idle second.

## How to read the decision

The [single-window probe](../../../../src/frame_study.rs) enables this hook only for `GLASS_FRAME_SCHEDULE=1` in a build with `presentation-trace`. The scheduler samples the Core Animation clock next to its monotonic opening timestamp. The negative `window_open_ms` is relative to the first update. At each decision the hook passes the actual `schedule_elapsed_ns` used by GPUI, before drawable acquisition. With no input this is the exact age since opening. The [grader](../../../../scripts/startup_frames.py) rejects traces where input restarted the clock. It allows 0.25 ms tolerance for the two clocks when checking the decision against the update and encoding timestamps. The branch boundaries use integer nanoseconds without any tolerance.

- At 60 Hz, the first draws of steps 23–31 that repeated came from `retry_reserve` at ages 902.850–986.152 ms. At the next `repeat_idle` submission, ages ranged from 911.159 to 994.482 ms. The scheduler had no receipt tracking the first attempt. These observations locate the extra work inside the last 100 ms reserved for recovery if a callback is lost.
- At 120 Hz, [step 39 of the reverse opaque run](reverse-1920-opaque-120.json) took the earlier `animation_eligible` branch at 814.130 ms and `repeat_idle` at 820.994 ms. The original appeared at 362.411 ms relative to the first update and its repeat at 370.746 ms. The elapsed clock did not restart. This repeat occurred before the reserve.

The 120 Hz timing is consistent with an early display tick. The [update loop](../../../../src/frame_study.rs) advances through all deadlines within 2 ms and reschedules callbacks that arrive earlier. Counting periods from update 1 puts the next two targets at about 316.669 and 325.002 ms. Update 39 at 323.246 ms was within the allowance for both. The following decision at about 330.118 ms was still more than 2 ms early for the next target of 333.336 ms. Update 40 came at 338.299 ms. This reconstruction is an inference because the probe does not record the producer's internal deadline.

These counts measure speculative work with tracing enabled. They do not establish a latency gain, test physical input or show that retries are safe to remove. Lost callbacks, explicit skips and cancellation require separate tests.

## Reproduce

Regrade the [manifest](captures.json) and run the deterministic checks from the repository root.

```sh
python3 scripts/startup_frames.py evidence/performance/metal/startup-schedule --check-recorded
python3 -m unittest discover -s scripts -p test_startup_frames.py
```

To collect new traces on a 120 Hz Mac, use a fresh output folder for each command and keep the windows in front without input. The first capture uses a single 60 Hz window. The second uses both launch orders. To reproduce the original policy, build the probe at `b87a1c654` and pass that executable to the current capture script.

```sh
./scripts/prepare
cargo build --locked --release --features presentation-trace --bin glassloom-probe
python3 scripts/startup_frames.py target/startup-smoke --capture target/release/glassloom-probe --smoke
python3 scripts/startup_frames.py target/startup-matrix --capture target/release/glassloom-probe
```
