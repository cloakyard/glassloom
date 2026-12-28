# Row selections during table drags

[Desktop tables](../../../crates/glassloom/src/table.rs) clone host state on each render and check for host corrections during a drag. Column resizing also saves the previous state and publishes an updated snapshot. Previously, each snapshot copied the full sets of selected and expanded row IDs, even when only a column width had changed.

The [table model](../../../crates/glassloom/src/table/model.rs) now shares each row set across snapshots. The first write to a shared set makes a private copy. Replacing a selection builds the new set directly. Equal sets from independent sources still compare by value. The public selection type and order stay the same.

## Cost of preparing and comparing snapshots

| Selected | Expanded | Row drag before | Row drag after | Column resize before | Column resize after |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 0 | 30 ns | 19 ns | 75 ns | 73 ns |
| 1 | 0 | 47 ns | 19 ns | 128 ns | 71 ns |
| 64 | 32 | 736 ns | 20 ns | 1.04 µs | 72 ns |
| 1,024 | 512 | 12.27 µs | 22 ns | 16.60 µs | 72 ns |
| 10,000 | 5,000 | 122.38 µs | 23 ns | 162.13 µs | 78 ns |

The [paired comparison](compare.rs) compiled the full state modules from `1f2e547ce` and `83f2dc134` with Rust 1.101.0 and `-O`. It used an Apple M2 Max running macOS 27.3.1 (26C91). Input was synthetic. Row drag repeats the snapshot, cached display-order lookup, state comparison and selection check performed while a row stays held. Column resize changes a single preferred width and repeats the before and after snapshots and comparison. The width is a logical float and the column key uses a shared string stand-in. The driver warms each case and alternates the order over [ten pairs](timing.csv). Times are medians of elapsed time per iteration in each batch.

These measurements exclude setup, determining new widths, finding a drop position, rendering, host callbacks and presentation. Creating a new state allocates two shared row sets. A changed selection can still cost time proportional to its size, as can comparing independently built sets. No physical pointer, touch, accessibility or Windows and Linux timing claims follow from this test.

The [regression test](../../../crates/glassloom/src/table/tests.rs) checks sharing during a width change, value equality after independent restoration, range replacement, additive selection, toggles, disclosure, hidden children and reconciliation against a replacement snapshot.

## Reproduce

Run from the repository root with both revisions available. The driver uses a temporary build directory and removes it on exit.

```sh
python3 evidence/performance/table-snapshots/run.py --recorded
python3 evidence/performance/table-snapshots/run.py > target/table-snapshots.csv
cargo test --locked -p glassloom --lib table::tests::snapshots_share
```
