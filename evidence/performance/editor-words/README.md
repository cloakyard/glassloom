# Word movement and selection in desktop editors

The [shared editor](../../../crates/glassloom/src/editor.rs) handles word jumps and deletions in search, text fields and documents. It also handles double clicks and stationary touch holds. A forward jump used to scan words from the beginning of the text. A backward jump scanned from the end.

The [new implementation](../../../crates/glassloom/src/editor/words.rs) looks for a reliable Unicode break within 64 scalar values on the starting side of the caret. It can restart at a space, tab, line boundary, ideographic comma or ideographic full stop. It leaves runs of spaces and CRLF pairs intact and preserves context for combining marks and joiners. The same Unicode iterator still determines the exact word. Without a suitable break the scan starts at the document edge as before. A masked field skips word lookups entirely.

## Correctness

The [paired harness](compare.rs) compares the three former lookups from commit `9f2857bf7` with the current Rust functions. Each of two runs checked **1,962,481 positions** across 80,000 generated strings. Forward endpoints, backward endpoints and double-click ranges matched exactly, including the empty string and final cursor positions. Every timed input also matched before measurement.

The [Rust tests](../../../crates/glassloom/src/editor/words.rs) include mixed spacing, Hebrew quotation marks, Arabic, Japanese punctuation, flags, emoji joined with a zero-width joiner, combining marks and words longer than the probe. The [editor tests](../../../crates/glassloom/src/editor.rs) cover the Shift anchor, selection, deletion, undo and masked input. The keyboard test reproduces jump-back through delete-first from the [SwiftUI field trace](../../interaction/fields/light/swiftui/states.txt), a [macOS 27.2.1 recording](../../interaction/fields/results.json) with [scripted keyboard input](../../../reference/interaction/fields.steps). The current run called the shared Rust handlers directly.

## Measurements

Apple M2 Max, macOS 27.3.1 (26C91), rustc 1.101.0 with `-O`, Unicode segmentation 1.14.0, December 29, 2026. The [first run](timing.csv) and [repeat](repeat.csv) each alternated execution order across 12 paired batches. Each batch sampled up to 67 positions evenly distributed across the input by Unicode scalar count, including both endpoints. The numbers below are medians of average elapsed time per lookup in nanoseconds.

| Input | Lookup | First before | First after | Repeat before | Repeat after |
| --- | --- | ---: | ---: | ---: | ---: |
| 4-byte field | Double click | 14.77 | 15.87 | 15.16 | 16.12 |
| 16-byte search | Previous word | 97.55 | 38.58 | 99.99 | 39.43 |
| 412-byte multilingual text | Next word | 1,517 | 84.21 | 1,538 | 84.39 |
| 412-byte multilingual text | Previous word | 2,184 | 91.75 | 2,179 | 88.53 |
| 412-byte multilingual text | Double click | 1,061 | 56.16 | 1,062 | 56.99 |
| 65,920-byte multilingual notes | Next word | 255,365 | 101.37 | 255,509 | 103.96 |
| 65,280-byte single line | Previous word | 116,200 | 304.62 | 116,025 | 303.80 |
| 7,680-byte Japanese text | Double click | 28,844 | 168.43 | 28,890 | 160.65 |
| 8,192-byte unbroken token | Double click | 18,941 | 19,252 | 19,284 | 19,121 |

The 4-byte field paid 0.96–1.10 ns more per double click. The unbroken token showed no consistent gain for that query. Long prose samples repeat phrases with frequent restart points. Results depend on the distribution of separators and cursor positions. These synthetic CPU measurements exclude text replacement, layout, glyph shaping, event delivery and display timing. They do not predict frame rates, physical touch latency or performance on Windows and Linux.

## Repeat

Run the first command from the project root to regrade both recordings. The remaining commands test the current library and write a fresh capture using the locked Unicode dependency from Cargo’s local registry.

```sh
python3 evidence/performance/editor-words/run.py
cargo test --locked -p glassloom --lib editor
python3 evidence/performance/editor-words/run.py --capture target/editor-words.csv
```
