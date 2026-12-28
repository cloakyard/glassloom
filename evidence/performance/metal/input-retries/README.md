# Recovering a skipped Metal frame

**Metal p95 settling time after a pause fell from 65.91 to 57.60 ms.** The revised renderer submitted 31% fewer draws across the 36 sequences. Every final position reached the screen according to Metal. Ten intermediate positions were still missing, and continuous 120 Hz motion remains outside the release budget.

The [Mac scheduler](../../../../patches/glass_pacing.rs) keeps a receipt for the current scene. Previously a zero presentation timestamp could leave it marked as skipped even while a replacement was in flight. This allowed copies to queue behind a successful replacement before the callback arrived.

After an ordered input draw, a known skip can now use the last reserved repeat opportunity one tick earlier. The animation guard and the full wait for an outstanding initial callback stay unchanged. Once a replacement encodes, the receipt goes back to pending unless another attempt already succeeded. The scheduler can then skip up to three speculative copies across the transition to idle. A second skip releases that wait. Missing callbacks still allow further attempts. Dirty frames, new input and explicit presentation keep their own paths. The late refresh remains inside the original one-second boost.

## After a pause

Each column covers 36 final positions and 32 intermediate ones. The submission count includes 36 late refreshes in each build. Delay to the first retry starts at the wheel event and ends at the encoding hook. Final latency starts at the last event of the pair, or the only event of a single step, and ends at the first positive Metal presentation timestamp for that step.

| Measurement | [Previous](before/results.json) | [Revised](after/results.json) |
| --- | ---: | ---: |
| Drawables submitted | 206 | 142 |
| Copies encoded after a successful submission but before confirmation | 70 | 0 |
| First submissions skipped | 44 | 44 |
| Positions retried | 28 | 36 |
| First retries displayed | 28 | 32 |
| Median time to encode first retry | 38.96 ms | 30.74 ms |
| Intermediate positions displayed before the following event | 12 | 16 |
| Intermediate positions displayed late | 4 | 6 |
| Intermediate positions missing | 16 | 10 |
| Final positions displayed | 36 | 36 |
| Final latency, median | 32.59 ms | 32.50 ms |
| Final latency, p95 | 65.91 ms | 57.60 ms |

In each build, 12 final positions needed a second attempt. All 12 reached the display on that attempt. The revised schedule also retried eight additional intermediate positions. Four first retries of intermediate positions failed to appear. Both builds respected the one-second deadline for every sequence.

The window streams tell a different part of the story. Final position p95 fell from 27.78 to 26.35 ms, compared with 30.60 ms in SwiftUI. Two more intermediate positions arrived late in the revised window stream. The on-screen order check uses drawable timestamps for Glassloom. The same Metal data is unavailable for SwiftUI, so the window results cannot establish a physical latency advantage.

## Continuous sweep

The two Glassloom builds shared 1,424 visible chart offsets across the four sweeps. At every shared offset, the first corresponding 224 × 80 px crops matched exactly. The [pixel and timing report](comparison.json) also measures the remaining optical differences against SwiftUI. The capture stream and Metal can see different sets of positions.

| Appearance and requested rate | Metal p95 before | Metal p95 after | Shown before | Shown after |
| --- | ---: | ---: | ---: | ---: |
| Light 60 Hz | 24.29 ms | 24.28 ms | 384 | 384 |
| Dark 60 Hz | 24.28 ms | 24.29 ms | 384 | 384 |
| Light 120 Hz | 32.59 ms | 40.92 ms | 383 | 384 |
| Dark 120 Hz | 40.30 ms | 40.21 ms | 383 | 383 |

Light 120 Hz regressed by one refresh in this trial. The p95 event-to-encode interval rose from 2.24 to 9.49 ms and the p95 GPU-end-to-presentation interval rose from 29.32 to 29.89 ms. These percentiles can refer to different frames. All missing sweep positions were first steps at 120 Hz. Investigate acquisition and event queue phase on repeated runs. The changed retry path targets recovery after a skip, and one sweep per condition cannot establish a causal effect on sustained latency.

## How the comparison works

On December 29, 2026 the [paired harness](../../../../scripts/compare-button) ran on an Apple M2 Max, macOS 27.3.1 (26C91), Xcode 27.3, Rust 1.101.0. Focused 2× windows used standard motion, transparency and contrast. Each process received 384 local wheel events moving stripes under a fixed button. After the sweep, a single event and eight pairs followed pauses of at least two seconds. Each pair used a minimum separation of 0, 25, 50 or 100 ms, in both orders around the single event.

For each appearance and requested rate, SwiftUI ran first. Each build uses that same recording. The old Glassloom build ran first in light 60 Hz and dark 120 Hz. The new build ran first in the other two cases. The builds share the shader, three synchronized drawables and the button code. The updated probe also contains a positional tab optimization outside this fixture. These are individual trials on a variable-refresh display. Other browser checks were finishing during the first SwiftUI reference. Timing varies with launch and load.

The baseline was `2638a0521` and the revised scheduler is in `a91186e89`. Probe SHA-256 values in launch order for the first pair were `8e26b5c3291afb8b45fe20e54c1b210320d086a91b9fd7e87ab3cb0fb782924b` and `25c0af4ce7ede42746d4691af13e3b67dfba20c24341501bb2ecf01443b4c0d7`.

## Scrolling past 24 controls

The [32 additional windows](continuous/results.json) used the [same two executables](continuous/captures.json) on this Mac. A moving photo passed beneath 24 independent lenses or three shared rows at 1920 × 1080 and 3840 × 2160. The larger drawable extends beyond the physical display. The test reversed both build and workload order. After 24 warm-up positions each window received 120 measured wheel updates followed by 2.5 seconds at rest. Each cell pools eight windows. Times are medians of window p95s, measured from the handler to the first positive Metal presentation timestamp.

| Requested rate | Previous | Revised | Distinct updates per build | Idle draws per build, last second |
| --- | ---: | ---: | ---: | ---: |
| 60 Hz | 28.37 ms | 28.15 ms | 960/960 | 0 |
| 120 Hz | 46.16 ms | 47.47 ms | 960/960 | 0 |

No measured drawable was skipped. Both builds repeated only the endpoint, with 23 total repeats before and 24 after. These runs test continuous delivery while the skip recovery path stays inactive. They give no evidence of an overall latency improvement. At 120 Hz five of eight pairs improved but the aggregate was slower. In particular, the 4K independent case went from 29.10 to 47.25 ms in forward order and from 44.12 to 40.69 ms in reverse. All windows exceeded the one-refresh budget.

## Replay

To reproduce, prepare each revision with `./scripts/prepare`, then run `cargo build --locked --release --features presentation-trace --bin glassloom-probe`. Save both executables at distinct absolute paths. Run the following from the updated checkout, using the first command’s reported capture directory as `$raw`.

```sh
scripts/compare-button --isolated --pulses --ordered --against "$before" "$after"
python3 scripts/compare_button_retries.py target/my-retries --archive "$raw"
python3 scripts/ordered_wheel.py target/my-continuous --capture "$before" "$after"
```

The [comparison](comparison.json) includes matched crops and separate window and Metal timings. Regrade the archived atlases, frame indices, input logs and presentation callbacks on any host with the Python analysis dependencies installed.

```sh
study=evidence/performance/metal/input-retries
python3 -m unittest scripts.test_button_retries scripts.test_button_motion
for build in before after; do
    python3 scripts/verify-button-presentation.py "$study/$build" --pulses --ordered --check-recorded
done
python3 scripts/compare_button_retries.py --check-recorded
python3 scripts/ordered_wheel.py "$study/continuous" --check-recorded
```
