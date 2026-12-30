# Choosing ink and backing over moving artwork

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
