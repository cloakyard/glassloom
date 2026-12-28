# Table sorting and disclosure

The [desktop table model](../../../crates/glassloom/src/table/model.rs) now borrows a sort key once per row in each sortable sibling group. It previously looked up two rows and their cells on every comparison. A stable sort still keeps tied values in manual order and missing cells last in either direction. Sorting does not call custom cell builders.

When the user closes every branch and clears the sort, the table can share the original root IDs. Open folders that contain only leaves can append their manual order in one operation. The model tracks this property once when building the snapshot. A [row move](../../../crates/glassloom/src/table/model/reorder.rs) changes order only within the same group. Older projections retain their IDs.

## Model time for 8,192 source rows

Each entry is the median time to return display order across twelve timed batches on an Apple M2 Max. Each [first run](timing.csv) and [repeat](repeat.csv) compares `05329b308` with the revised model in the same optimized binary.

| Action | First run, before → after | Repeat, before → after |
| --- | ---: | ---: |
| Reverse numeric sort over mixed ranks | 6.177 → 0.636 ms | 5.728 → 0.663 ms |
| Reverse text sort, including ties and missing cells | 4.632 → 1.035 ms | 4.193 → 0.937 ms |
| Reverse numeric sort over ordered ranks | 0.479 → 0.299 ms | 0.449 → 0.260 ms |
| Reverse numeric sort with every folder expanded | 1.758 → 0.538 ms | 1.564 → 0.440 ms |
| Close and reopen all folders in manual order | 0.106 → 0.038 ms | 0.103 → 0.038 ms |
| Close and reopen one folder under numeric sort | 1.934 → 0.577 ms | 1.689 → 0.483 ms |
| Read the same cached order | 4.3 → 4.3 ns | 4.4 → 4.4 ns |

The revised model took less time in all 432 paired batches that changed the order across 32, 512 and 8,192 rows. Cache hits took about the same time. An unchanged table already reuses its cached order during scrolling.

## Scope and tradeoffs

The [fixture](compare.rs) uses synthetic host state on macOS 27.3.1 (26C91), arm64 and Rust 1.101.0. It compiles both complete table models with the unused view layer stubbed and shared strings represented by `Arc<str>`. Each table has three columns. Nested cases use one parent and seven children per group. The text case leaves one in eleven cells absent and draws labels from 191 strings. Each case compares four complete ID sequences before timing, for 84 exact comparisons per run. Each batch alternates the two states and times their average cost. The build that runs first alternates between batches.

Only the call to obtain display order and disposal of the returned handle are timed inside the loop. Source construction, preparing host state, layout, drawing and presentation are excluded. These figures describe CPU work on one Mac. Physical input latency, frame cadence and other platforms remain unmeasured here.

On a 64-bit host the temporary sort entry now holds a borrowed pointer alongside each ID, adding 64 KiB for 8,192 siblings before any scratch space used by the stable sort. Strings and cell contents stay in the source. The model retains a branch flag per sibling group. Peak memory was not measured.

## Reproduce

The first command grades the saved batches, including row counts and position-weighted order checksums calculated independently in Python. A live capture requires Rust and the previous revision in Git. Choose an unused output path. The [driver](run.py) removes its temporary binary after the run.

```sh
python3 evidence/performance/table-order/run.py
python3 evidence/performance/table-order/run.py --capture target/table-order.csv
cargo test --locked -p glassloom --lib table::tests
```

The [table tests](../../../crates/glassloom/src/table/tests.rs) cover held projections while moving rows, mixed numeric and text keys, missing cells, manual ties, a disabled sort column and nested disclosure.

## Retina comparison

On the M2 Max with Xcode 27.3, macOS 27.3.1 and a 2× display, a 36 pt divider drag and return left 161 pt for Genre. Hiding Genre pushed Tracks to its 194 pt maximum. Restoring Genre required the other two columns to give back 80.5 pt each. Rounding the first share to 81 pt displaced both dividers by one device pixel.

The Mac example now passes the backing scale to [`toggle_column_at_scale`](../../../crates/glassloom/src/table/model.rs). The original `toggle_column` still uses whole logical points. The [test](../../../scripts/test_table.py) reads the original screenshots in sRGB and measures both edges of each painted rule. The first two dividers now occupy physical columns 515–516 and 837–838, the same as SwiftUI.

| Restored widths in points | Previous | Revised | SwiftUI |
| --- | --- | --- | --- |
| Light | [248, 161, 114](retina/light/before/gpui/shown.png) | [248.5, 161, 113.5](retina/light/gpui/shown.png) | [248.5, 161, 113.5](retina/light/swiftui/shown.png) |
| Dark | [248, 161, 114](retina/dark/before/gpui/shown.png) | [248.5, 161, 113.5](retina/dark/gpui/shown.png) | [248.5, 161, 113.5](retina/dark/swiftui/shown.png) |

In both appearances, the live [replay](../../../scripts/verify-table.py) passed 24 table states, 37 edits and 24 grouped-selection states. Separate runs passed 27 position states and 51 column states per theme. The verifier checked selection and row markers, scroll thumbs, column positions, disclosure, drag and drop stability. The host toolbars display different commands. Full image equality, animation timing and VoiceOver speech are outside this comparison. The [external accessibility client](../../../scripts/verify-outline-client.py) passed 13 checkpoints and the table and sidebar navigation replay passed all 68 states across both themes.

The SwiftUI reference reserves a permanent scrollbar using a process argument. With overlay scrollbars on this Mac, the final edge instead reached 549.5 pt, compared with 533 pt for a reserved gutter. The app's scrollbar policy remains fixed. On macOS 27 the reference establishes the divider grip before measuring travel and sends repeated header clicks outside the system double-click interval. The replay uses generated input.

### Replay on a 2× Mac

For the saved comparison, run `PYTHONPATH=scripts python3 -m unittest test_table.RetinaTableTests`. The live run needs Swift, the prepared Mac Rust workspace, screen recording access, Pillow and NumPy. Keep the test windows active. The following commands use Bash from the repository root.

```bash
set -eu
cargo build --locked --release -p glassloom-probe
probe="${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
root=$(mktemp -d "$PWD/target/retina.XXXXXX")
xcrun swiftc reference/interaction/{ControlRecording,TableReference}.swift \
  -target "$(uname -m)-apple-macos26.0" -o "$root/swift-table"
for theme in light dark; do
  ref="$root/$theme/swiftui"
  out="$root/$theme/gpui"
  mkdir -p "$ref" "$out/positions" "$out/columns"
  "$root/swift-table" "$ref" "$theme" reference/interaction/table.steps -AppleShowScrollBars Always
  "$probe" --capture-table "$out" "$theme" >"$out/app.log" 2>&1
  python3 ports/table_replay.py "$out"
  GLASS_TABLE_POSITION=1 "$probe" --capture-table "$out/positions" "$theme" >"$out/positions/app.log" 2>&1
  python3 ports/table_replay.py "$out/positions" --positions
  GLASS_TABLE_COLUMNS=1 "$probe" --capture-table "$out/columns" "$theme" >"$out/columns/app.log" 2>&1
  python3 ports/table_replay.py "$out/columns" --columns
done
python3 scripts/verify-table.py --mac "$root" --retina
```
