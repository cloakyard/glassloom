# Switch, slider and toolbar lift

The [shared response](../../../crates/glassloom/src/spring.rs) blends a cubic rise or return with the incoming velocity of an interruption. A transition from rest needs only the base cubic. After braking, both the correction and its derivative are zero. The renderer can skip the correction in either case.

The [paired replay](bench.rs) checked **612,612 input tuples**. Position and velocity matched bit for bit, including the instant of release. This covers the three launch profiles, 1,001 release times per profile, 101 points during each return and a new press during that return. These are generated inputs to the scalar function. They exclude drawing, screen latency and individual controls' additional deformation.

## Cost per position and velocity pair

On December 27, 2026, the Mac run used an Apple M2 Max, macOS 27.3.1 (26C91) and Rust 1.101.0 with optimization. Each side evaluated at least a million inputs per round. Two warm-up rounds preceded twelve measured rounds with alternating launch order. The time columns give median nanoseconds per input. The ratio is the median of the twelve paired before/after ratios. The final column counts rounds in which the revised code took less time.

| Movement | Before, ns | Revised, ns | Paired ratio | Faster rounds |
| --- | ---: | ---: | ---: | ---: |
| Press | 6.79 | 5.05 | 1.36× | 12/12 |
| Release | 6.70 | 3.81 | 1.75× | 12/12 |
| Interruption | 6.65 | 5.74 | 1.16× | 12/12 |
| Catch | 6.68 | 5.93 | 1.14× | 12/12 |

## Reproduce

From a full Git checkout with both revisions, run the following commands. The [saved timings](paired.csv) can be inspected with Python alone. CPU load, compiler and clock speed affect the timing. The correctness check compares the actual outputs before measuring each group.

```sh
python3 evidence/performance/rust-lift/summary.py
mkdir -p target
scripts/check-lift 88091f5b7 e94c081d3 > target/lift.csv
python3 evidence/performance/rust-lift/summary.py target/lift.csv
```
