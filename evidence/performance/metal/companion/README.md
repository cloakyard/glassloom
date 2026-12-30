# The first position after a pause beside another animation

**A second animation did not preserve the first movement after three seconds of rest.** Metal reported a presentation time for step 73 in 11 of 12 short restarts and in none of the 12 long restarts. Keep three drawables by default. The shorter queue still lost the first position in one short restart.

| Requested pause | Neighbor | First position presented | Measured positions missed | Median time to first change |
| --- | --- | ---: | ---: | ---: |
| 420 ms | Still | 5/6 | 1 | 20.770 ms |
| 420 ms | Moving | 6/6 | 0 | 20.765 ms |
| 3 s | Still | 0/6 | 11 | 51.232 ms |
| 3 s | Moving | 0/6 | 9 | 54.085 ms |

Time to first change starts when AppKit queues step 73. If that step never appears, the clock keeps running until the next presented position. In [one three-second trial](live/forward-3000-120-3-still.json), steps 73 through 75 all disappeared. Across the 12 long restarts, the GPU finished the first submission within 2.919–4.394 ms of enqueue. Every one of those submissions returned a zero presentation timestamp.

The [short restart that missed](live/forward-420-120-2-still.json) finished on the GPU at 6.745 ms. Its presentation callback arrived at 29.557 ms, 19.575 ms after the next input was queued. A callback can arrive too late to retry the first position before input changes. See the [earlier queue study](../queue-timing/README.md).

## Latency across the whole gesture

Each row gives the median of eight window p95 values in milliseconds for presented positions. Independent percentiles do not add together.

| Input rate | Drawables | Presented | Enqueue to presentation | Update to presentation | GPU work | GPU end to presentation |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 120 Hz | 3 | 950/960 | 38.96 | 38.94 | 1.35 | 30.64 |
| 120 Hz | 2 | 953/960 | 30.78 | 30.62 | 1.40 | 22.33 |
| 60 Hz | 3 | 956/960 | 23.97 | 23.93 | 1.32 | 18.90 |

Metal reported 2,859 of 2,880 measured positions, including three retries that recovered step 74. One additional position disappeared during warmup. No measured update reached presentation within one input interval. All 24 windows made zero submissions in the final idle second. The [per-window results](live/results.json) separate missed positions, retries, dispatch time, GPU work and callback lag.

## Conditions

On December 30, 2026 an Apple M2 Max ran macOS 27.3.1 (26C91) with driver 363.5.5 and a 3456 × 2234 built-in display at 2×, maximum 120 Hz, Aqua, standard contrast and transparency. One optimized probe drew 24 moving circles over a photograph using a shared 1920 × 1080 backdrop. Each foreground window received 72 ordered synthetic wheel updates, a pause, then 72 more. Only the first 24 updates were warmup. Measured gaps from handling step 72 to queuing step 73 spanned 437.7–440.9 ms and 3002.2–3149.8 ms.

An independent [AppKit panel](Companion.swift) displayed a 24 pt dot beside the probe. It stayed centered or moved 160 pt each way in 720 ms using Core Animation. The companion sampled the presentation layer and visibility at 10 Hz in both conditions. The [capture log](live/captures.json) retains those observations and binary and trace hashes. The second pass reversed the order of all 12 cases.

Other builds and headless checks shared the Mac. No VM, simulator or window recording ran during the study. The samples cannot establish physical scanout, touch latency, a causal effect of the second animation or 4K behavior. Compare the next three-second restart against an independent window stream.

## Replay

From the repository root, run the [grader](check.py) and its negative tests on the saved traces.

```sh
d=evidence/performance/metal/companion
python3 "$d/check.py" "$d/live"
python3 "$d/test_companion.py"
python3 scripts/presentation_trace.py "$d/live/forward-420-120-2-still.json" --step 73
```

For a fresh capture use a Mac with at least 1500 pt of screen width, 2× scaling and a maximum refresh rate of 120 Hz. Keep the probe active and use a new output directory.

```sh
./scripts/prepare
d=evidence/performance/metal/companion
cargo build --release --locked --features presentation-trace --bin glassloom-probe
mkdir -p target
xcrun swiftc -swift-version 6 -parse-as-library -O "$d/Companion.swift" -o target/companion
python3 "$d/check.py" target/companion-restart --capture "${CARGO_TARGET_DIR:-target}/release/glassloom-probe" target/companion
```
