# Moving a selection in a desktop table

With 65,536 rows and an earlier snapshot still in use, moving two adjacent rows took 31.68 µs in the [first run](timing.csv) and 30.76 µs on [repeat](repeat.csv). The previous implementation took 621.03 µs and 618.48 µs. The new implementation was faster in all 24 paired batches for this case.

The [shared table model](../../../crates/glassloom/src/table/model/reorder.rs) finds one selected ID and checks its neighbors before scanning the full group for selection membership. Once it validates a contiguous block and a destination, it rotates just the affected span. A second owner still gets an independent copy of the order. For scattered moves the table normally supplies IDs in sibling order, so intervening runs can be copied together. If a host supplies the IDs in a different order, a set lookup reconstructs the original sequence. That last case showed much smaller gains.

## Model time per move

The [paired benchmark](compare.rs) compares `9bea5f7ac` and `334dbfe0a`. Values are medians of twelve batch means, in microseconds per completed request. The earlier snapshot stays alive until the new projection is available except in the single-owner case.

| Rows | Action | First run, before → after (µs) | Repeat, before → after (µs) |
| ---: | --- | ---: | ---: |
| 32 | Move two adjacent rows | 0.560 → 0.216 | 0.559 → 0.225 |
| 8,192 | Move two adjacent rows | 75.34 → 4.65 | 74.13 → 4.44 |
| 65,536 | Move one row | 157.01 → 30.64 | 159.57 → 32.02 |
| 65,536 | Move two adjacent rows | 621.03 → 31.68 | 618.48 → 30.76 |
| 65,536 | Move two adjacent rows, single owner | 616.05 → 21.89 | 620.47 → 22.39 |
| 65,536 | Move eight adjacent rows | 759.09 → 33.00 | 725.75 → 32.92 |
| 65,536 | Gather two scattered rows | 623.54 → 114.70 | 621.17 → 115.38 |
| 65,536 | Gather the same rows with IDs reversed by the host | 623.11 → 593.81 | 622.42 → 587.89 |

On December 29, 2026 an Apple M2 Max running macOS 27.3.1 (26C91) compiled both full table models in the same binary with Rust 1.101.0 for arm64 and `-O`. The driver uses synthetic commands and substitutes minimal types for unused view interfaces. Each timed step resolves a move, applies the request and reads the visible row IDs. Adjacent moves alternate Alt-Up and Alt-Down near the middle. A gather moves two rows separated by one sibling to the preceding position, then restores the original snapshot. The order of the old and new models alternates across batches.

The driver checks the complete projected order and selection before measurement. It also enumerates 156,864 requests against a six-row table. Lengths zero through five include duplicate IDs, stale IDs, missing anchors and append. Both models applied exactly 2,834 requests. They agreed on every returned order and on preservation of the shared projection for rejected moves. The [nested table tests](../../../crates/glassloom/src/table/tests.rs) exercise every selection and gap with an expanded descendant, including reversed host requests.

These figures cover CPU model work. ID lookup and copying a shared projection still scale with table length. The benchmark excludes physical input, painting, accessibility and frame presentation. Linux and Windows timing remain unmeasured.

## Repeat

The first command checks both saved runs. The second compares the earlier revision from local Git history with the current files and writes to a fresh path.

```sh
python3 evidence/performance/table-moves/run.py
out=$(mktemp -d)
python3 evidence/performance/table-moves/run.py --capture "$out/moves.csv"
```
