# Choosing ink and backing over moving artwork

For the most recent measurements, see [repeated colors and press feedback](#repeated-colors-and-press-feedback).

On an Apple M2 Max, the [shared Rust solver](../../../crates/glassloom/src/calibration.rs) took **6.76 µs per 64-point photograph sample set**, down from 21.30 µs. An independent run measured 6.80 µs and 21.15 µs. Both runs matched the previous foreground and backing opacity bit for bit in 311,440 cases each.

## What changed

The solver validates all supplied colors once. A uniform field or a fully opaque backing needs one optical evaluation per opacity. For mixed artwork it checks the per-channel minimum and maximum colors first. Adding more colors can only lower or preserve the worst contrast of each ink. A failed trial can therefore stop early. A passing trial still checks the actual artwork, since the response of glass to a saturated detail can fall outside the range suggested by those two colors.

A 1 KiB table decodes the 256 sRGB levels already produced by the optical model. Raw samples retain their original precision for adaptive appearance. The material curves, six opacity subdivisions, 4.5∶1 and 5.5∶1 targets, shader inputs and fallback policy are unchanged.

## Measurements

Median nanoseconds per decision on December 30, 2026, with macOS 27.3.1 (26C91) and Rust 1.101.0. Each column pair compares `3e15a50d8` with the optimized code. The [benchmark](compare.rs) alternates which implementation runs first over 16 pairs per row. All 192 warm pairs improved across the two runs.

| Input | [First run](timing.csv) before | After | [Repeat](repeat.csv) before | After |
| --- | ---: | ---: | ---: | ---: |
| One gray point | 144.4 | 111.6 | 144.6 | 110.8 |
| Two colors, transparent or partial backing | 705.8 | 462.0 | 695.5 | 455.7 |
| Two colors, full backing | 216.6 | 74.5 | 212.4 | 74.3 |
| 64 points on a photograph | 21,303.9 | 6,760.4 | 21,153.0 | 6,797.6 |
| 64 generated colors | 18,482.3 | 6,223.5 | 18,271.4 | 6,093.0 |
| 64 copies of one color | 6,285.0 | 270.2 | 6,168.3 | 271.4 |
| First use in a fresh process, one color | 563.0 | 2,125.0 | 312.5 | 1,625.0 |

**First use costs more.** Initializing the table and running the first decision added about 1.3–1.6 µs in the two median comparisons. The first-use row starts a separate process per pair and excludes process launch. Each observation times a single call and is sensitive to timer resolution and scheduling.

The [driver](run.py) samples an 8 × 8 grid at six horizontal positions of a 160 × 48 region on each of [coffee](../../../reference/groups/coffee.png), [camera](../../../reference/groups/camera.png), [rocket](../../../reference/groups/rocket.png) and [Chelsea](../../../reference/groups/chelsea.png). The photo timing uses five strengths, both adaptive tones, active windows and standard contrast. The two-color cases use the nine [native label study](../../../reference/luminance-metal.rs) pairs. Timings cover the CPU solver with supplied samples. They exclude image decoding, history updates, input dispatch, GPU rendering and presentation. No windows or simulated input were used. Other CPUs and actual frame delivery remain unmeasured.

## Correctness and replay

Before warm timing, the benchmark checks all channels and the opacity as floating-point bits, including rejection of invalid inputs. It covers all gray levels, split fields, photographs, custom profiles, empty sets, partial alpha, nonfinite values, both appearances, active and inactive windows, increased contrast and both adaptive policies. Rust unit tests also compare each decoded level with the continuous transfer function and exercise a mixed field where the component bounds alone would leave the backing too thin.

Check saved runs with Python 3. For a fresh run, use a [prepared checkout](../../../scripts/prepare) with the baseline commit available, Pillow, Rust and an unused output path. The driver extracts both solver implementations and GPUI's color arithmetic into one optimized CPU-only executable.

```sh
study=evidence/performance/material-solver
python3 "$study/run.py"
python3 "$study/run.py" --capture target/material-solver.csv
cargo test --locked --offline -p glassloom --lib --tests
```

## Reusing sRGB levels for adaptive material

The next pass compares `5b7701d72` with the [revised history](../../../crates/glassloom/src/adaptive_material.rs) and foreground solver. Both use the same 1 KiB table. Glassloom now recognizes exact 8-bit samples from the app, passes the optical model’s final byte values straight to the table and retains the continuous transfer function for fractional inputs. Once even a black remainder would select light, the history can skip further color conversions. It still validates every sample, so a transparent pixel at the end clears that decision.

| Median CPU time per call, ns | Run 1 before → after | Run 2 before → after |
| --- | ---: | ---: |
| Choose material over a 64-pixel photo crop | 843.6 → 250.1 | 826.2 → 244.7 |
| Choose material over mixed byte and fractional colors | 835.2 → 410.4 | 837.4 → 409.8 |
| Choose material over fractional colors | 822.9 → 824.3 | 822.9 → 832.8 |
| Solve ink and backing over a photo crop | 6,547.0 → 6,039.3 | 6,472.5 → 6,015.8 |
| Choose material and solve ink and backing together | 6,606.9 → 5,667.1 | 6,600.4 → 5,810.2 |

The combined work took **12–14% less CPU time** in the two [history](history.csv) [runs](history-repeat.csv). Each alternated order for 16 rounds on the same Mac and toolchain as above. Both versions saw all 24 photo crops with one strength per crop in the combined test. The two separate [solver](history.solver.csv) [runs](history-repeat.solver.csv) used the broader strength and tone matrix above. Their medians cannot be added to the history timings. The pure fractional path took 0.2–1.2% longer. Checking for a table match on every channel of these gradients had cost about 17% in the first experiment. The revised history takes the continuous path when both initial colors contain a fractional channel.

Each run matched 65,536 successive history decisions and 311,440 solver results, including invalid or partially transparent samples. The Rust tests also bracket each switching threshold and every byte level with adjacent floats. [Offscreen Metal](../../interaction/luminance/metal/README.md) checks the resulting label pixels separately. These CPU timings exclude GPU work, drawing and presentation.

Use [history.py](history.py) to check both saved runs or capture a new pair with [history.rs](history.rs). The capture command also writes a sibling `.solver.csv` file.

```sh
python3 evidence/performance/material-solver/history.py
python3 evidence/performance/material-solver/history.py --capture target/history.csv
```

## Repeated colors and press feedback

On December 30, 2026 the [foreground solver](../../../crates/glassloom/src/calibration.rs) in `e3bb4c46f` took **0.86 µs to choose ink and backing over 64 alternating samples of two colors**, down from 3.95 µs in `2de405779`. Over photographs, the same decision took 12–14% less CPU time. These are isolated Rust timings from an M2 Max, macOS 27.3.1 (26C91), using Rust 1.101.0 with optimizations.

The solver prepares one response curve per decision. Clear and Frosted each contribute on one side of Regular, so only the relevant curve runs. An already opaque backing skips the opacity search. In a field with exactly two colors, the solver scores each color once per opacity trial and still checks the component bounds. It validates every sample, including the last. Adaptive appearance continues to count every pixel in the mean.

The [probe](compare.rs) alternated execution order over 16 pairs. Times below are median nanoseconds per decision with the feedback overlay absent or at the [shared press opacity](../../../crates/glassloom/src/button.rs) of 34/255. The held trials use that opacity on the same sample sets as the rest trials. A button can ask for this protection before the press starts.

| Input | [Rest A](feedback.csv) | [Rest B](feedback-repeat.csv) | [Held A](feedback.held.csv) | [Held B](feedback-repeat.held.csv) |
| --- | ---: | ---: | ---: | ---: |
| 64 alternating samples, two colors | 3,948 → 855 | 3,950 → 859 | 3,622 → 943 | 3,673 → 949 |
| 64 photograph samples | 5,936 → 5,098 | 5,827 → 5,116 | 6,912 → 6,252 | 6,932 → 6,202 |
| 64 generated colors | 5,155 → 5,009 | 5,139 → 4,919 | 5,458 → 5,082 | 5,437 → 5,076 |
| One gray point | 96 → 92 | 96 → 91 | 154 → 146 | 155 → 145 |
| Two points on an opaque backing | 60 → 58 | 61 → 58 | 80 → 65 | 79 → 65 |

Each binary checked 311,530 inputs, including 90 alternating sets. Foreground channels and backing opacity matched bit for bit. A second build also compared the predicted RGB values for every valid sample before timing the solver. Those [rest](feedback.faces.csv) and [held](feedback.faces.held.csv) builds and their [rest repeat](feedback-repeat.faces.csv) and [held repeat](feedback-repeat.faces.held.csv) matched as well. Adding the extra call site changed timings. The alternating sets still ran 3.8–4.5× faster, but one gray point took 9–10 ns longer at rest and 23 ns longer with feedback. Cold calls showed no consistent improvement. Timing here excludes rendering, input events, GPU work and presentation.

Regrade the saved pairs with `python3 evidence/performance/material-solver/run.py --feedback`. Add `--capture target/probe.csv` to write four fresh reports. The capture needs the baseline commit, the prepared GPUI source, Rust and Pillow. The [capture driver](run.py) also supports both the original and private solver signatures so the historical comparisons above can run again.
