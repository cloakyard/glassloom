# How long an agent waits for the native slider

December 27, 2026 · Apple M2 Max · macOS 27.3.1 · Xcode 27.3 · Rust 1.101 · Python 3.15.3 · Node 26.15.1. The fixture used a hidden 360 × 200 pt GPUI window, Light appearance, standard motion, contrast and transparency, and 2× Metal readback. The input simulated GPUI activation, focus and Right arrow. Each process started at 50 and checked a single change to 55.

## Repeating the same request

The [first version](before.json) at `17ec1e052` rebuilt the renderer source tree on every request. The [revised version](after.json) at `153623e47` verifies both its inputs and staged bytes before reuse, and optimizes the PNG encoder dependencies in this development build. It still calls Cargo and starts a fresh process. Each set includes 30 warm commands after one excluded warmup. The initial, focused and final PNG hashes agreed across both sets.

| Milliseconds | Before median | After median | Before p95 | After p95 |
| --- | ---: | ---: | ---: | ---: |
| CLI start to exit | 1,578 | 1,049 | 1,607 | 1,077 |
| Prepare sources | 454 | 21 | 487 | 22 |
| Cargo, unchanged | 286 | 300 | 303 | 313 |
| Rust main to first observation | 142 | 145 | 159 | 155 |
| Encode three PNGs and write | 140 | 16 | 143 | 17 |

Median wall time fell 33.5%. The first observation includes AppKit launch, initial layout and one synchronous readback. Stage times overlap the command total. The unchanged Cargo step became slightly slower. The comparison includes extra geometry checks and Cargo's executable report in the second version. It does not isolate each change.

## Editing a Rust example

The [edit series](edits.json) used a fresh temporary checkout and an empty Rust target directory with the host Cargo registry cache available. The first result took 35.74 s including 33.13 s in Cargo. The [driver](../../../scripts/measure-inspect-edits.py) then moved the orange stripe behind the slider preview between 58 and 61 pt. It wrote the next change immediately after each JSON result. All 30 saves changed the input and the final PNG. Each position returned a consistent pair of hashes. The original position matched the unchanged keyboard run.

| Milliseconds | Median | p95 | Maximum |
| --- | ---: | ---: | ---: |
| Write to JSON line with one final PNG | 1,932 | 2,155 | 2,183 |
| Incremental Cargo build | 1,169 | 1,231 | 1,234 |
| Rust main to first observation | 140 | 160 | 165 |
| Encode final PNG and write | 6 | 6 | 6 |

These samples include polling and debounce for this write pattern. They cover edits to the example, with the library and renderer unchanged. Editing a shader or the library can require a different build. p95 uses the 29th sorted observation of 30. These are development feedback times. Measuring presentation latency or comparing with SwiftUI requires a separate matched run without readback.

## Faster repeat inspections and the cost of an edit

At `bfb26f777`, the inspector converted Metal pixels with Accelerate and launched a stable executable after checking its bytes against Cargo's product. It continued to run Cargo and start a fresh process on each replay. The [readback test](../../../scripts/check-inspect-readback) compares all 65,536 channel and alpha pairs at six layouts against the scalar conversion, including odd widths and row padding.

The [30 repeated commands](reuse.json) produced the same three PNG hashes as the preceding run. Median command time fell **40.6%**. The [30 alternating edits](reuse-edits.json) produced the same final image hashes at 58 and 61 pt as the earlier edits. Both tests used the setup above. Results combine the changes in the inspector and do not isolate an individual optimization.

| Milliseconds | Previous median | New median | Previous p95 | New p95 |
| --- | ---: | ---: | ---: | ---: |
| Unchanged command, three PNGs | 1,049 | 623 | 1,077 | 654 |
| Unchanged Cargo build | 300 | 298 | 313 | 308 |
| Unchanged process launch through exit | 588 | 143 | 602 | 169 |
| Rust main to first observation on unchanged input | 145 | 99 | 155 | 123 |
| Edited example, write to JSON with one PNG | 1,932 | 1,899 | 2,155 | 2,156 |
| Incremental Cargo build | 1,169 | 1,222 | 1,231 | 1,270 |

The first cold command in the new edit series took 34.45 s. The watcher now waits for consecutive matching metadata samples and backs off when idle. Median time outside the replay timer fell from 100 to 42 ms for immediate saves. Incremental builds took longer, leaving the end-to-end p95 essentially unchanged. Profiling the build and link steps is the next priority. These measurements cover the agent's development loop. They cannot establish a frame-rate or input-latency advantage over SwiftUI.

## Running scenarios in parallel

The [47-scenario comparison](suite.json) at `6cdeafdbc` used the same Mac and settings as above. The driver ran the full catalog at that revision with all PNGs enabled. It used a warm Rust build and started one fresh hidden GPUI process per scenario. One build supplied every process in each run. The runner checked the source fingerprint again before publishing the report.

| Run order | One worker | Four workers | Identical initial and final PNGs | Identical intermediate PNGs |
| --- | ---: | ---: | ---: | ---: |
| One, then four | 47.794 s | 13.335 s | 94/94 | 127/246 |
| Four, then one | 47.776 s | 13.336 s | 94/94 | 124/246 |

Mean command time dropped from 47.78 to 13.34 seconds, **3.58× faster** across the two pairs. All four runs used the same executable and passed 3,117 checks on 340 frames each. Checkpoint order, inputs, values, callback counts and recognizer actions agreed. File hashes were recomputed for every capture. Intermediate pixels varied during animation. Waits use elapsed wall time, and the runner samples individual frames without controlling the presentation clock.

### Expanded catalog with the checkbox

The [53-scenario repeat](suite-expanded.json) at `8221eb7e6` added the [checkbox and picker interruption cases](../../macos/inspection/selection/README.md). The same driver and settings checked 3,381 assertions and 367 frames per run. Each job count ran twice with the order reversed.

| Run order | One worker | Four workers | Identical initial and final PNGs | Identical intermediate PNGs |
| --- | ---: | ---: | ---: | ---: |
| One, then four | 49.359 s | 13.838 s | 106/106 | 139/261 |
| Four, then one | 49.437 s | 13.865 s | 106/106 | 141/261 |

Four workers took **13.85 s on average**, down from 49.40 s for one worker. That is 3.57× faster for this catalog. The driver verified matching checkpoint order, input, activation, value and callback counts across every run. It also checked focus, handled presses and recognizer actions where reported.

The speedup applies to evaluating independent scenarios. It does not measure single-control latency, smoothness or GPU throughput. Two pairs are insufficient for percentile estimates. The [driver](../../../scripts/measure-inspect-suite.py) uses the checkout’s current catalog. Subsequent additions change the workload.

## Including continuous slider releases

On December 27, the [69-scenario run](timeline-suite.json) used macOS 27.3.1, Apple M2 Max, a 2× display, Light appearance and standard motion, contrast and transparency. Each run used the same warm executable to check 477 frames and 4,305 assertions. The [timeline fixture](../../../reference/inspection/timeline.rs) adds 16 interactions with synthetic contact timestamps. Its post-lift samples use elapsed wall time and one explicit GPUI frame at a time.

| Order | One worker | Four workers | Matching initial and final PNGs | Matching intermediate PNGs |
| --- | ---: | ---: | ---: | ---: |
| One, then four | 61.165 s | 17.145 s | 138/138 | 145/339 |
| Four, then one | 61.266 s | 16.873 s | 138/138 | 144/339 |

Four workers reduced mean elapsed time from 61.22 to 17.01 seconds, a 3.60× speedup for the inspection suite. The driver compared callback histories and settled values exactly. Each of the four intermediate glide values had to agree with the response curve at its measured time. The raw report includes those samples. Intermediate images can differ when the spring is sampled at a different instant.

The timed revision was `c640dfe1e`, before the [350 ms spring calibration](../../macos/inspection/momentum/README.md#rust-release-comparison). It used a 360 ms response for the quick release and the same 450 ms edit deadline. A rerun on the current checkout checks the new response. These timings measure the development loop. They cannot establish presentation smoothness or a performance lead over SwiftUI.

## Taking over a moving slider

The [79-scenario benchmark](handoff-suite.json) ran on December 27, 2026, around 12:56–12:59 UTC at `e68fe595e`, before the short switch drag was added. The same M2 Max ran macOS 27.3.1 with a hidden 360 × 200 pt Metal window at 2×, Light appearance and standard motion, transparency and contrast. Every run used the same input fingerprint and executable, started one GPUI process per case and passed 5,137 checks on 566 frames.

Four workers reduced mean command time from **69.08 s to 18.88 s**, a 3.66× speedup. Replay time excludes source preparation, the warm Cargo build and command overhead. Wall time covers the full command, including PNG generation, before the driver independently verifies the captures.

| Run | Workers | Wall time | Replay time | Slider time at sampling |
| --- | ---: | ---: | ---: | ---: |
| 1 | 1 | 69.064 s | 68.584 s | 104.24–107.61 ms |
| 2 | 4 | 18.846 s | 18.378 s | 104.69–106.73 ms |
| 3 | 4 | 18.924 s | 18.447 s | 105.79–106.38 ms |
| 4 | 1 | 69.099 s | 68.626 s | 104.22–106.64 ms |

The [driver](../../../scripts/measure-inspect-suite.py) checked 13 glides per run against the spring over the measured sampling interval. The table above gives the range of pre-paint times from lift. The report also records the post-paint clock, binding fraction and travel in points for each glide. Six scenarios finish at a value that depends on the sample. The table below gives their final binding fractions, rounded to six decimals.

| Run | Re-grip and cancel | Right arrow | Disable | Resize | Deactivate | Reduce Motion |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0.721076 | 0.731074 | 0.720392 | 0.720057 | 0.719881 | 0.720580 |
| 2 | 0.720037 | 0.730389 | 0.720602 | 0.720571 | 0.720558 | 0.720591 |
| 3 | 0.720621 | 0.730458 | 0.720645 | 0.720529 | 0.720408 | 0.720529 |
| 4 | 0.720560 | 0.729871 | 0.720533 | 0.720567 | 0.720545 | 0.720582 |

Right arrow advanced its own sample by 0.01. The other five retained or restored their samples. A host correction and Escape ended at fixed values of 0.25 and 0.50. The driver checked editing histories, callback counts, the re-grip position and the rendered cap center. The largest recorded takeover center error was 0.211 pt, within the 0.75 pt limit.

The driver recomputed the SHA-256 digest of each PNG. In both pairs (runs 1–2 and 3–4), all 79 initial and 73 fixed final images matched, as did 147 of 408 intermediate images. All six sample-dependent final images differed in each pair. The report lists these separately because the same synthetic contact timestamps can produce different sampled positions on the live animation clock.

For the same workload, use the 79-case revision above, warm the build once and run the suite command below. The driver alternates worker order and reads the catalog from the checkout. These two pairs measure inspection throughput for that catalog. They cannot establish tail latency, on-screen smoothness or a speed advantage over SwiftUI.

## Including both Library windows

The [96-scenario run](library-suite.json) used an M2 Max, macOS 27.3.1, Metal, 2× light appearance, standard contrast, motion and transparency on December 27, 2026 at `6e775ec39`. The runner saved 717 PNGs and passed 6,813 checks in each of four runs. The three [Library cases](../../macos/inspection/library/README.md) cover 31 of those frames. The driver checked every PNG hash and dimension and compared control state in both orders.

| Worker order | One worker | Four workers | Matching initial PNGs | Matching fixed final PNGs | Matching intermediate PNGs |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 then 4 | 107.00 s | 30.66 s | 96/96 | 90/90 | 212/525 |
| 4 then 1 | 125.26 s | 31.03 s | 96/96 | 90/90 | 209/525 |

Four workers took **30.85 s** on average versus **116.13 s** for a single worker, a 3.76× speedup. These wall times include command startup, the warm build, hidden-window replays and PNG encoding. Simulator and browser checks ran concurrently, so absolute times cannot be compared directly to earlier catalogs.

Motion continued between inputs. The six interrupted glides finished at positions determined by their own sampled values. All six final PNGs differed in each pair and passed their time-dependent checks. The comparison excludes those six from the fixed final count. This experiment measures agent turnaround. It does not measure display latency or compare application performance with SwiftUI.

## Reproduce

Use the [native inspector setup](../../../docs/agent-inspection.md#inspect-native-controls-on-macos) and run one command at a time. The edit driver removes its temporary workspace and Rust build when it exits.

```sh
mkdir -p target
python3 scripts/measure-inspect-macos.py > target/keyboard-times.json
python3 scripts/measure-inspect-edits.py > target/edit-times.json
python3 scripts/measure-inspect-suite.py > target/suite-times.json
```
