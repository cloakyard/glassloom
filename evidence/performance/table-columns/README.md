# Reusing desktop table column layouts

Scrolling a table or changing its selection leaves the columns in place. The [shared desktop table model](../../../crates/glassloom/src/table/model.rs) keeps the last fitted columns for each data source. [Rendering and width queries](../../../crates/glassloom/src/table.rs) can reuse that layout when the available width, preferred widths, hidden keys and column order all match. A table with the same settings but a different schema has its own cache.

The host, the current view and a saved state share column preferences until an edit. A new table can also share empty row sets and preferences. Fitting still distributes space in declaration order before applying the saved display order. Compact orders of up to six keys use a direct lookup. Larger orders look up each visible key once during sorting.

## Measurements

The [first run](timing.csv) and [repeat](repeat.csv) compared the checkout with `7cf524d62` on December 30, 2026, using an Apple M2 Max, macOS 27.3.1 (26C91), arm64 and Rust 1.101.0. Columns with saved preferences use custom widths, hide every fifth column starting at index three, and display the remaining keys in reverse order. All 18 workloads had lower medians in both runs. Individual batches varied.

| CPU time for 12 columns | First run, ns before → after | Repeat, ns before → after |
| --- | ---: | ---: |
| Construct an empty table and fit once | 891.08 → 736.07 | 879.02 → 737.55 |
| Reuse default columns | 176.88 → 16.53 | 192.08 → 16.61 |
| Reuse saved columns | 2,288.76 → 16.74 | 2,271.39 → 16.44 |
| Change window width every frame | 2,343.20 → 848.29 | 2,256.64 → 835.88 |
| Drag a divider and publish the new widths | 2,932.11 → 1,335.61 | 2,920.07 → 1,377.06 |
| Alternate between two views with different orders | 1,483.34 → 665.89 | 1,476.60 → 660.80 |

The [probe](compare.rs) compiled both versions into one optimized binary. It compared every visible column index and width bit for 128 inputs per workload, 2,304 layout pairs per run. The subsequent timing loop alternated which version ran first. The numbers are medians of twelve batch means, with 8,192 iterations for four columns, 4,096 for twelve and 1,024 for 48.

The construction case recreates the schema and empty state with already allocated keys. It excludes process startup and one-time initialization. The remaining cases copy the host state, obtain fitted columns and compare the new state with the previous view. Window and divider inputs cycle through 16 positions. The divider case includes saving the prior state and copying each change back to the host.

These synthetic inputs exercise the Rust models with `f32` pixels and `Arc<str>` keys. Cell creation, platform input, paint, presentation and assistive technology are outside this measurement. Windows and Linux timing remain unmeasured for this change.

## Reproduce

Run `python3 evidence/performance/table-columns/run.py` with the baseline commit available locally. Use `--recorded` to summarize and check both saved CSV files without rebuilding. The [table tests](../../../crates/glassloom/src/table/tests.rs) cover retained snapshots, stale hidden keys, new schema columns, fractional window widths, alternate views and cancelled divider drags. Run `cargo test --locked -p glassloom --lib table::` to exercise them with GPUI types.
