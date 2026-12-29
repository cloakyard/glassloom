# Desktop table keyboard navigation

A single Shift–Arrow used to scan the row order up to three times to find the cursor, destination and range anchor. The [shared desktop table model](../../../crates/glassloom/src/table/model.rs) now keeps two indices per data source, 16 bytes on a 64-bit host. It checks each index against the requested stable ID in the current order before using it. Regular navigation already knows the destination index. Home and End can jump directly to the boundary.

The check matters when two table views use different sort orders or when a folder closes during selection. If an index is stale, the model looks up the ID again. If an anchor disappears from the visible order, the next range starts at the destination. [Regression tests](../../../crates/glassloom/src/table/tests.rs) cover these paths, including an old snapshot retained across a manual row move.

## Cost per navigation command

On December 29, 2026 the [first run](timing.csv) and [repeat](repeat.csv) compared `a2bd12358` with `e0b6c75f1` on an Apple M2 Max running macOS 27.3.1 (26C91), arm64 and Rust 1.101.0. Each number is the median of twelve batch means in nanoseconds per key. The first build to run alternated between batches.

| Command | Rows | First run, before → after (ns) | Repeat, before → after (ns) |
| --- | ---: | ---: | ---: |
| Arrow | 32 | 95.3 → 84.3 | 97.7 → 86.1 |
| Shift–Arrow | 32 | 133.9 → 106.1 | 139.1 → 109.1 |
| Arrow | 8,192 | 2,606.5 → 82.8 | 2,639.6 → 85.3 |
| Shift–Arrow | 8,192 | 7,755.6 → 107.3 | 7,762.5 → 108.6 |
| Arrow | 65,536 | 20,074.7 → 90.3 | 20,813.6 → 85.7 |
| Shift–Arrow | 65,536 | 60,199.3 → 109.4 | 62,699.1 → 114.7 |
| Page Up and Page Down | 65,536 | 20,573.6 → 89.8 | 20,343.3 → 86.9 |
| Home and End | 65,536 | 10,184.2 → 82.2 | 10,230.6 → 82.1 |
| Host replaces cursor before each Arrow | 65,536 | 15,333.3 → 15,299.8 | 15,326.9 → 15,430.2 |

All 192 paired batches of the four keyboard sequences at 8,192 and 65,536 rows took less time. Replacing the cursor with unrelated host positions still requires scanning the IDs. At 65,536 rows that workload cost about 15.3 µs either way. Range selection still builds the selected ID set, so the cost grows with the selected range.

## Workload and scope

The [fixture](compare.rs) compiles both complete models into one optimized binary. It uses synthetic key commands on a cached descending numeric order with nonconsecutive IDs. Arrow and page trials begin on the last row, move up eight times and reverse. Pages span three rows. Shift selects between one and nine rows. Home and End alternate. The separate host trial selects scattered positions in the second half before each Up command.

Every run compares 960 individual transitions before timing. Each check requires the same returned index, stable cursor ID and complete selected set. The [reader](run.py) independently derives a checksum covering those observations per sequence. The timed loop includes fetching the visible order, applying the command and updating selection. It also includes the extra selection in the host trial.

The view layer is stubbed and shared strings use `Arc<str>`. These are model CPU measurements. Live keyboard dispatch, scrolling, rendering, assistive technology and Windows and Linux timings remain unmeasured here. The archived replay tests check the existing recordings and their verifier.

## Repeat

From the repository root, read the saved runs and exercise the model and archived checks.

```sh
python3 evidence/performance/table-navigation/run.py
cargo test --locked -p glassloom --lib table::
PYTHONPATH=scripts python3 -m unittest test_table
```

For a new comparison use a fresh output path and a checkout containing the baseline revision. The driver builds with `rustc -O` and removes the temporary binary.

```sh
python3 evidence/performance/table-navigation/run.py --capture target/navigation.csv
```
