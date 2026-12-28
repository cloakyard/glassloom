# Reusing tab springs

The [tab motion controller](../../../../crates/glassloom/src/navigation/lens.rs) now derives its lift spring once per change of duration. The lens, shoulder and backing keep separate values, velocities and turn times. A release using the same spring can also reuse its coefficients. Each release stores its own response so changing the style after lift cannot retime an existing return. The controller stores two extra f64 coefficients per row. The public API and spring equations are unchanged.

## CPU replay

On December 29, 2026, the [replay](measure.py) compared `12deefad1` and `a3e29eed8` on Apple M2 Max, macOS 27.3.1 (26C91), Rust 1.101.0. It used [216 saved XCTest contacts](../../../interaction/apple-27/tabs/README.md) from iPhone 17 and iPad A16 simulators on iOS and iPadOS 27.3, covering both appearances.

In the [untimed comparison](../slots/replay.rs), **8,386 samples** matched bit for bit across pressure and its derivative (f64), visible lift, lens bounds and backing geometry (f32). Highlight, held and active state, and release outcomes also agreed. The [unit test](../../../../crates/glassloom/src/navigation/lens.rs) checks pointer and touch through mid-press duration changes, a release with a different duration, reduced motion and a new press.

| Controller cost | Previous median | Revised median | Median paired reduction | Faster pairs |
| --- | ---: | ---: | ---: | ---: |
| [First run](first.csv) | 177.77 ns | 172.85 ns | 2.5% | 11/12 |
| [Repeat](repeat.csv) | 177.85 ns | 173.79 ns | 1.9% | 12/12 |

The [driver](../slots/bench.rs) alternates execution order, discards two warmup pairs and records twelve pairs of 134,176 samples per build. CSV columns are round, order, build (0 previous, 1 revised), number of samples and elapsed nanoseconds. Timing includes row setup, contact dispatch, hit testing, release and the standard public `GlassTabDrag` frame sample. It excludes the extra pressure and plate checks, painting and display scheduling. These results cover local Rust CPU work. Onscreen latency, physical input and visual agreement with SwiftUI were not measured in this replay.

All 480 library tests passed in the release profile with presentation tracing enabled.

## Reproduction

The first command checks the saved timing pairs. To verify the controller and replay both revisions, run the remaining commands in a prepared checkout with one release GPUI library.

```sh
python3 evidence/performance/tab-lens/pressure/measure.py
cargo test --release --locked -p glassloom --features gpui/glass-presentation-trace --lib
python3 evidence/performance/tab-lens/pressure/measure.py "${CARGO_TARGET_DIR:-target}/release"
```
