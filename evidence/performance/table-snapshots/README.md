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

## AppKit selection and navigation

The Mac [outline peer](../../../crates/glassloom/src/outline_access.rs) previously made another copy of the selected IDs for accessibility on every redraw. Now it shares the table snapshot and keeps the native selection pairs when both membership and row order stay unchanged. Single-selection lists pass one optional ID directly. Changes to focus, bounds and visible row content still publish on every redraw. Sorting, disclosure, model replacement or changed selection recompute display positions. Clearing the selection replaces the previous pairs with an empty set.

On an M2 Max running macOS 27.3.1 (26C91), the [native fixture](../../../reference/interaction/OutlineRanges.m) held the same immutable [1,024-row selection across 120 resizes](appkit/reuse.txt), replaced it with different IDs of the same count, then cleared it. It loaded no labels. A [separate accessibility client](appkit/ranges.txt) asked for the last three entries in 100,000 rows, queried the last one again and triggered scroll and press actions. The bridge fetched exactly three labels.

The [external client](appkit/client/results.json) passed 13 checkpoints across the table and sidebar. In a separate [68-state test](appkit/navigation/results.json), scripted AppKit actions and key events covered paging, offscreen selection, sorting, hiding and restoring rows, and stale actions. Each appearance checked 248 visible and 107 offscreen row observations on the 2× built-in display with standard motion, transparency and contrast. VoiceOver was off. These checks cover the accessibility API, leaving actual speech and user navigation open.

The original short-window fixture centered a 192 pt sidebar on a half point. Rounding both edges produced a 193 pt viewport and exposed a one-point strip of a seventh line. The [replay](../../../src/outline_study.rs) now aligns the origin to a whole point and requests the specified content size. The 2× grader converts embedded display profiles to sRGB and accounts for the native one-pixel title bar rule. The [1× reference](../../interaction/outlines/navigation/results.json) retains its original reduced motion and transparency requirements.

To check both archives from the project root, run the commands below. The [table workflow](../../../.github/workflows/table.yml) includes the native fixture and the independent client.

```sh
data=evidence/performance/table-snapshots/appkit
python3 scripts/verify-outline-client.py "$data/client" --check-recorded
python3 scripts/verify-outline-navigation.py --retina "$data/navigation" --check-recorded
python3 scripts/verify-outline-navigation.py --check-recorded
```
