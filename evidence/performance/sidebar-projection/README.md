# Sidebar selection while scrolling

A sidebar keeps a row selected when it scrolls out of view. Closing a folder can hide that selection until the folder opens again. In both cases the [previous implementation](https://github.com/cloakyard/glassloom/blob/a4addaf8af569abcf7b665fe90d9407ee4e78254/crates/glassloom/src/outline_access.rs) could build a hash table for every expanded row just to locate a single ID. The sidebar also traversed its flattened tree three more times to collect headings, display indices and stable IDs.

[GlassList](../../../crates/glassloom/src/list.rs) now collects those three sets of values and the current selection as it visits the expanded rows. A selected row has a display index and a stable ID. Its heading offsets only affect scrolling. A collapsed selection has no current pair. Changing either the index or ID publishes a new pair, while an unchanged pair allows the [AppKit peer](../../../crates/glassloom/src/outline_access.rs) to retain its existing selection data. A retained accessibility node that moved still gets a fresh lookup. A table with multiple selections keeps its existing membership and ordering rules.

## Measured CPU time

On December 29, 2026 an Apple M2 Max running macOS 27.3.1 (26C91) completed all 432 paired batches faster with the updated code. For an 8,192-row list with the selection offscreen, preparing the list and its accessibility selection took about **85 µs**, down from 182–184 µs. The table shows the median time per traversal for a selection outside the twelve painted rows, except for the first entry.

| Source rows | Scenario | [First run](timing.csv), before → after | [Repeat](repeat.csv), before → after | Median paired time saved |
| ---: | --- | ---: | ---: | ---: |
| 32 | First row selected | 1.47 → 0.85 µs | 1.15 → 0.64 µs | 43.8%, 44.5% |
| 512 | Last row selected | 12.70 → 5.86 µs | 12.41 → 5.88 µs | 53.0%, 52.5% |
| 8,192 | Last row selected | 182.14 → 84.28 µs | 184.24 → 84.91 µs | 53.7%, 53.8% |
| 8,192 | Selected row moves | 183.91 → 85.06 µs | 187.64 → 86.26 µs | 53.7%, 54.1% |
| 8,192 | All folders open | 342.57 → 126.24 µs | 339.33 → 126.43 µs | 63.4%, 63.3% |
| 8,192 | Selection hidden | 328.51 → 125.17 µs | 330.07 → 125.66 µs | 62.5%, 62.1% |
| 8,192 | Repeated disclosure | 336.31 → 125.39 µs | 341.56 → 130.08 µs | 62.6%, 61.9% |

Each capture included 78,624 measured traversals. The previous implementation built 65,520 reverse indexes to resolve the selection. The new implementation built zero. It prepared 26,352 selection replacements, preserving updates whenever the selected row moved, disappeared or returned. Both builds agreed on every checked projection.

## Method

The [driver](run.py) extracts the Rust list model, projection, accessibility setup and row lookup from `a4addaf8a` and the checkout. The [fixture](compare.rs) compiles both with Rust 1.101.0 in one optimized binary. The static labels use borrowed strings and the unused marker color uses four floats. The input is synthetic. Each list has four sections, three headings and twelve painted rows. A folder has seven children. The disclosure case closes and reopens the last folder. The moving case swaps the final two rows, with the same stable ID selected throughout.

Before timing, both builds compare all 72 projections across three list sizes, six workloads and four successive traversals. The checks cover headings, row indices, IDs, levels, focus, selection, disclosure and the index/ID pairs that AppKit would receive. Each timed batch supplies 32,768 source rows split among lists of the stated size. The order alternates for two warmup pairs and twelve measured pairs. Each batch starts without a previous accessibility snapshot. The reported percentages use the median of the per-pair savings.

The measurements include flattening, allocating row metadata, selecting or reusing the current pair and dropping earlier snapshots. The fixture prepares the source rows and the twelve painted records before starting the clock. It excludes GPUI layout, AppKit calls, screen reader queries, physical input, drawing and presentation. These CPU figures apply to the Mac accessibility path. No timing claims follow for Windows, Linux or Web.

## AppKit integration

The release probe on macOS 27.3.1 (26C91) reproduced the archived [Retina navigation captures](../table-snapshots/appkit/navigation) byte for byte. Both appearances covered 30 table and 38 sidebar states in total. An external accessibility client reproduced all [13 checkpoints](../table-snapshots/appkit/client), including press and scroll on retained row references. VoiceOver was off. These checks cover programmatic actions and the accessibility tree. Speech remains unverified.

The local SwiftUI sidebar comparison matched 20 states per appearance, including four hidden selections each. The largest header center error was 0.25 pt and the largest badge edge error was 0.5 pt. The release probe had SHA-256 `51c93bb148e196a6078e49a3ccb1c6250d9daa24c3db9d174fa44f696d3938bf`.

## Reproduce

Run the first command to regrade the archive. A new capture needs macOS, Rust, the previous revision in the local Git history and an unused output path. The driver removes the temporary binary after each run.

```sh
python3 evidence/performance/sidebar-projection/run.py
python3 evidence/performance/sidebar-projection/run.py --capture target/sidebar-comparison.csv
cargo test --locked -p glassloom --lib list::tests
cargo test --locked -p glassloom --lib outline_access::tests
```
