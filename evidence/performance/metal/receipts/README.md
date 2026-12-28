# Metal animation at the display refresh rate

A 120 Hz animation on a 120 Hz display can replace every scene before a presentation callback could prevent a redraw. The [scheduler](../../../../patches/glass_pacing.rs) now asks for confirmation on the first animation draw. It skips the request while consecutive animation ticks replace the scene. When a display tick asks to repeat a scene, the scheduler resumes tracking. Slowing or stopping can cost one extra submission. A failed submission, cancellation or ordinary draw also resets the sequence.

The [probe](../../../../reference/FrameTrace.m) records the scheduler's decision on each drawable. It separately requests presentation timestamps for **all** draws in both builds, including ones the scheduler ignores. This distinction lets us count the work removed and still detect dropped updates.

## What reached the screen

On December 29, 2026, the built-in 120 Hz display of an Apple M2 Max Mac ran macOS 27.3.1 (26C91), light appearance, 3456 × 2234 at 2×. VMs and simulators were stopped. Each build moved a photograph under 24 controls, using independent and opaque controls at 1920 × 1080 and shared rows at 3840 × 2160. The 4K drawable exceeded the panel size. GPUI drove the animation without pointer or wheel input.

All 3,456 positions appeared across [24 windows](results.json), including 576 warmup updates. Every window stopped submitting during its final idle second. Each row combines six windows, with both launch orders represented. The timing columns show the median of the six window p95 values after warmup.

| Requested rate and build | Scheduler requests during warmup | Requests after warmup | Extra draws | Total GPU time | Update to screen | GPU completion to screen |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 60 Hz before | 144 | 28 | 32 | 547.56 ms | 27.83 ms | 25.22 ms |
| 60 Hz after | 144 | 32 | 33 | 554.80 ms | 28.28 ms | 25.28 ms |
| 120 Hz before | 144 | 120 | 0 | 614.77 ms | 39.05 ms | 31.15 ms |
| 120 Hz after | 6 | 0 | 0 | 635.14 ms | 32.91 ms | 28.75 ms |

At 120 Hz the scheduler eliminated 258 of 264 requests. At 60 Hz the faster display still asks for repeated scenes, and the new build used four more requests and one extra draw. GPU totals include every command buffer during warmup and measurement. They rose at both rates. Some windows slowed down, including a 120 Hz trial that delivered 110.7 updates per second. This comparison isolates the callback saving. Latency varies by window and GPU submission cost did not improve.

**All 24 windows missed the 16.7 or 8.3 ms update-to-screen budget.** The largest measured delay followed GPU completion. Pacing and display queue depth still need work. Stage percentiles describe different frames and cannot be added together. This is a continuous animation study. It does not establish input latency, comparative SwiftUI performance or behavior on other displays.

## Reproduce

The [grader](../../../../scripts/receipt_frames.py) checks the [capture manifest](captures.json), environment, tracking flags, delivery, per-draw workload and idle behavior. Each 120 Hz pair must reduce total scheduler requests without increasing submissions. The latency result is reported separately.

```sh
python3 -m unittest discover -s scripts -p test_receipt_frames.py
python3 scripts/receipt_frames.py evidence/performance/metal/receipts --check-recorded
```

For new traces, use two checkouts on a Mac with a 120 Hz display. Build the instrumented baseline at `b09df0434` and the revised scheduler with `./scripts/prepare` followed by `cargo build --release --locked --features presentation-trace`. Set `BEFORE` and `AFTER` to the respective absolute paths of `target/release/glassloom-probe`. Stop VMs and simulators and keep the test windows in focus. From the revised checkout, choose a new output directory.

```sh
python3 scripts/receipt_frames.py target/receipt-comparison --capture "$BEFORE" "$AFTER"
```
