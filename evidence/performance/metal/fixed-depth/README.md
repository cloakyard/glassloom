# Metal input cadence with a fixed drawable limit

**Keep three drawables by default.** At 120 Hz, two drawables shortened p95 latency from enqueue to presentation in all eight pairs. One gain was only 0.015 ms. At 60 Hz the shorter queue produced more long gaps in every pair. A test that checked only the 120 measured positions would also have missed a lost first position during warmup.

## Results

Each row covers eight foreground windows. Rates divide the 952 intervals by the sum of the eight elapsed spans, excluding the gaps between trials. Each latency is the median of eight trial p95s in milliseconds. The clocks overlap. The wait occurs before encoding finishes, and GPU end to display includes system presentation delay.

| Requested Hz | Drawables | Enqueued/s | Presented/s | Enqueue to display | Handler to display | Drawable wait | GPU end to display | Estimated missed slots |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 120 | 3 | 116.90 | 115.86 | 42.403 | 42.376 | 8.392 | 33.189 | 34 |
| 120 | 2 | 117.27 | 117.05 | 32.322 | 32.289 | 6.883 | 22.593 | 24 |
| 60 | 3 | 60.01 | 60.13 | 28.965 | 28.821 | 0.148 | 25.138 | 132 |
| 60 | 2 | 60.00 | 60.06 | 27.820 | 27.684 | 0.141 | 24.993 | 229 |

All 3,840 measured changes appeared in order, with no submissions in the final idle second. **Every measured update took longer than one requested refresh** from handler to display. Of 768 warmups, 767 appeared. Metal returned zero for [step 1 of the forward 1080p independent run with two drawables](forward-1920-independent-120-2-default.json). Step 2 was the first visible position.

- At 120 Hz, gaps over 12.5 ms between enqueues fell from 24 to 20. The probe posts one wheel event per eligible callback and skips elapsed deadlines. A slow producer can therefore finish all 120 positions at a lower rate. In reverse order at 1080p with independent glass, the rate fell from [116.10](reverse-1920-independent-120-3-default.json) to [110.70](reverse-1920-independent-120-2-default.json) presentations/s even as p95 latency improved.
- At 60 Hz, the three-drawable runs had 136 short, 684 nominal and 132 long presentation gaps. With two drawables the counts were 231, 492 and 229. Long gaps with a short neighbor rose from 103 to 211. These categories use one, two or at least three estimated 120 Hz ticks. The panel varies its refresh rate. The counts cannot establish actual missed hardware refreshes.

## Conditions and replay

On December 29, 2026 the same release probe at `12deefad1` ran in both orders on an Apple M2 Max with macOS 27.3.1 (26C91), built-in 3456 × 2234 display, 2× Aqua, standard contrast and transparency. Each synchronized window used the ordered wake with a fixed limit for the input sequence, a moving photograph and 24 independent circular lenses or three joined rows of eight. Both the 1920 × 1080 and 3840 × 2160 sizes refer to Metal drawables. A separate physical 4K display, physical wheel or touch latency, SwiftUI comparison and other GPUs remain unverified.

The [results](results.json) preserve both clocks, gaps, presentation order, warmup losses, idle checks and the rate for each window. The [receipts](captures.json) bind all traces to one executable. Incomplete measured sequences cannot report a full-window presentation rate. Run the first command to verify the archive. The remaining commands collect a new study on a 120 Hz Mac. Keep the probe windows in front and avoid other wheel input during capture.

```sh
python3 scripts/ordered_depth.py evidence/performance/metal/fixed-depth --fixed --check-recorded
./scripts/prepare
cargo build --locked --release --features presentation-trace --bin glassloom-probe
python3 scripts/ordered_depth.py target/new-fixed-depth --fixed --capture "${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
```
