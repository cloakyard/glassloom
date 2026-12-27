# Switch, slider and toolbar lift

A control entering a turn can still have speed in the original direction. The [shared lift function](../../../../crates/glassloom/src/spring.rs) now calculates only the speed limit for the boundary it is approaching. When motion continues toward the target, the correction can reuse the same normalized time as the cubic. When motion initially goes the other way, the two clocks stay independent. Their original braking window, incoming velocity and endpoint are unchanged.

An ordinary nonzero launch now uses three scalar divisions in the source expression instead of six. During braking it uses five instead of seven. Only a catch that could exceed the ordinary launch speed needs the exact rate. These counts describe the arithmetic before compiler optimization.

## Independent checks

[Results](results.json) compare `90ad65732` and `1f56969b6`. A [boundary check](boundaries.rs) exercises 18,480 input tuples, including both signs of zero, very small displacements and values adjacent to the speed limit and braking endpoint. The [paired driver](../bench.rs) compares another 612,612 tuples from three launch profiles, 1,001 hold lengths and 101 sampling points on each return. The position and derivative must match bit for bit on every input.

The [controller replay](check.py) then compares exact states at 48,858 points from the [72 archived macOS mouse traces](../../control-samples/README.md). The SwiftUI switch and toolbar sessions used macOS 27.2.1 and the sliders used 27.3.1. Separately, the [initial](../../../interaction/apple-27/slider-returns-0.3/README.md) and [repeat](../../../interaction/apple-27/slider-returns-0.3/repeat/README.md) slider sessions used XCTest on iPhone 17 and iPad (A16) simulators running iOS and iPadOS 27.3 (24C64), both appearances. The 40 thumb gestures include holds, continuous and stepped drags and returns. They exclude bare rail contacts. The test uses the sampled X coordinates and timestamps, including intermediate coalesced motion. It samples a virtual 60 or 120 Hz clock until half a second after lift.

All 6,280 samples at 60 Hz and 12,536 samples at 120 Hz matched. The replays compare the sampled geometry, slider derivatives and animation flags between Rust revisions. They do not grade native pixels, event dispatch or delivery to a physical display.

## Paired CPU comparison

The [paired run](paired.csv) measured one scalar lift and its instantaneous velocity. Each of 12 timed rounds alternated the order of the two controllers after two warm-up rounds. Every block ran at least one million samples. The table gives median nanoseconds per pair and the median ratio within each round.

| Movement | Original, ns | Revised, ns | Original / revised | Faster rounds |
| --- | ---: | ---: | ---: | ---: |
| Press | 5.18 | 4.27 | 1.22× | 12/12 |
| Release | 4.08 | 3.62 | 1.13× | 12/12 |
| Interruption | 5.96 | 4.89 | 1.22× | 12/12 |
| Re-grip | 6.12 | 5.00 | 1.22× | 12/12 |

The [first run](first.csv) of the same optimized binary gave 1.23×, 1.14×, 1.24× and 1.23× respectively. The first run began during other build activity. The paired run followed the build. Exploratory trials during concurrent compilation were noisy and are excluded. Both recorded runs used Rust 1.101.0 with `-O` on one Apple M2 Max running macOS 27.3.1 (26C91) on December 27, 2026. These results cannot establish an improvement in frame rate, GPU time or input latency.

## Reproduce

On a checkout containing both revisions, the numerical replay requires Python 3 and Rust. The Cargo tests also require a prepared checkout and cached dependencies. Exact floating-point digests can vary across platforms.

```sh
set -e
study=evidence/performance/rust-lift/limits
python3 "$study/check.py" | diff -u "$study/results.json" -
python3 evidence/performance/rust-lift/summary.py "$study/paired.csv"
scripts/check-lift 90ad65732 1f56969b6 > target/repeated-lift.csv
python3 evidence/performance/rust-lift/summary.py target/repeated-lift.csv
cargo test --offline --locked -p glassloom --lib --tests
```
