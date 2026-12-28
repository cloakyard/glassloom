# Reusing positional tab geometry

The public [GlassTabDrag controller](../../../../crates/glassloom/src/navigation/lens/drag.rs) uses each slot’s index as its identity. A stable layout now needs one comparison against the last valid rectangles. It previously validated every edge, built and compared a numeric ID for every slot, and compared the rectangles. The controller also uses the existing hit test on release. Apps using [GlassTabView](../../../../crates/glassloom/src/navigation/lens.rs) still check their actual IDs for reordering.

The API still validates changes made in place. Its regression test covers a host accepting a previous selection during the next press, invalidating the grip on resize, removing the selected slot, nonfinite coordinates and overflow on the right edge. The positional row keeps its rectangle allocation and allocates no synthetic keys.

## CPU replay

On December 29, 2026 the [driver](bench.rs) compared the optimized Rust controllers at `2638a0521` and `c1576ca27` on an Apple M2 Max running macOS 27.3.1 (26C91), Rust 1.101.0. The [input](../../../interaction/apple-27/tabs/README.md) comes from 216 saved XCTest contacts on iPhone 17 and iPad A16 simulators running iOS and iPadOS 27.3, in both appearances. The driver requests a sample at the start of each row, down, every move, release and each saved checkpoint. Both controllers received the same event times and the host accepted valid selections immediately.

All **8,386 samples** agreed bit for bit on the four lens coordinates and lift, with identical highlight, held and active flags and release outcomes. This includes 5,794 move events and 1,944 release checkpoints. The comparison checks behavior against the previous Rust implementation. It does not measure agreement with SwiftUI images or physical touch.

| Sample cost | Previous median | Revised median | Median paired reduction | Faster pairs |
| --- | ---: | ---: | ---: | ---: |
| [First run](first.csv) | 189.75 ns | 180.76 ns | 4.9% | 12/12 |
| [Repeat](repeat.csv) | 191.31 ns | 181.53 ns | 5.1% | 12/12 |

The [replay](replay.rs) includes row setup, dispatch, hit testing, tracking, release and the CPU calculation of each frame. It excludes parsing, painting and display scheduling. The timing loop alternates run order, discards two warmup pairs, and times 16 passes (134,176 samples) per build in each pair. CSV columns give round, order within the pair, build (0 previous, 1 revised), samples and elapsed nanoseconds. These are small per-sample savings on this host with other work running. A visible latency improvement has not been measured.

## Reproduction

The first command checks the saved timing pairs. For a live replay, build one release GPUI library and pass its profile directory to the second command. Use a checkout that contains both revisions. The [script](measure.py) compiles both controllers into one temporary executable with the same spring implementation and GPUI types.

```sh
python3 evidence/performance/tab-lens/slots/measure.py
python3 evidence/performance/tab-lens/slots/measure.py "${CARGO_TARGET_DIR:-target}/release"
```
