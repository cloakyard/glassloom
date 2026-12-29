# Desktop editor range queries

Search, fields and multiline editors translate between platform UTF-16 offsets and the UTF-8 byte ranges in Rust strings. The [editor](../../../crates/glassloom/src/editor.rs) used to walk to each requested endpoint separately. Returning a short substring could also require a third walk to report the adjusted range.

The [shared conversion](../../../crates/glassloom/src/editor/utf16.rs) resolves the start and continues from the adjusted boundary to the end. It returns both ranges together. A partial surrogate pair rounds forward, including when the selection lies inside marked text. ASCII offsets map directly. Mixed text can skip whole UTF-8 prefixes because each scalar occupies at least as many bytes as UTF-16 units. The converter retains no text or per-document index. Work near the end still grows with document length.

## Short substring reads

The [first run](timing.csv) and [repeat](repeat.csv) measured the unmasked input handler's range conversion, adjusted range and owned substring together. Each entry shows the previous and updated medians in nanoseconds per request. The queries requested one to four UTF-16 units near the end of each sample.

| Input | UTF-8 bytes | First run (ns) | Repeat (ns) |
| --- | ---: | ---: | ---: |
| Search | 4 | 29.49 → 23.24 | 31.22 → 24.78 |
| Japanese and emoji | 10 | 30.43 → 25.11 | 31.47 → 25.05 |
| Address | 20 | 61.92 → 28.26 | 60.92 → 26.78 |
| Multilingual caption | 29 | 67.52 → 41.79 | 67.38 → 41.23 |
| Mixed paragraphs | 1,640 | 3,050 → 158 | 2,936 → 154 |
| English | 64,800 | 117,675 → 564 | 117,728 → 581 |
| Arabic, Japanese and emoji | 66,000 | 101,958 → 3,371 | 99,597 → 3,418 |
| Japanese | 62,000 | 84,649 → 3,318 | 82,904 → 3,235 |

All 192 paired batches of these reads were faster. The [harness](compare.rs) also times UTF-16 to byte conversion alone (`select`), the reverse (`report`), and reads at the start (`prefix`). One tradeoff appeared in both runs. For the 10-byte Japanese and emoji input, selection conversion alone went from 7.32 to 7.90 ns and from 7.31 to 7.66 ns. Prefix reads remained below 32 ns for all updated medians, even in the longest documents.

## Scope and reproduction

On December 29, 2026, both runs used an Apple M2 Max with macOS 27.3.1 (26C91) and rustc 1.101.0. The [runner](run.py) compiles the range methods and unmasked read bodies from `fee3d4d77` and the working tree (captured at `4a73974fc`) in one optimized binary with `rustc --edition=2024 -O`. A minimal editor holds the string. Each of 12 paired batches alternates which implementation runs first. Medians use elapsed time per request within each batch.

Before timing, each run checked the byte ranges, adjusted UTF-16 ranges and copied text for 131,072 synthetic requests plus all timed examples. Cases include empty text, reversed and oversized requests, combining marks, direction changes and emoji sequences. The Rust tests also check every Unicode scalar against standard UTF-16 counts, all 96 byte alignments across counting blocks and repeated preedit replacement and cancellation.

Regrade the saved measurements with the first command. A fresh capture needs the baseline commit in the local Git history and an unused output path.

```sh
python3 evidence/performance/editor-offsets/run.py
mkdir -p target
python3 evidence/performance/editor-offsets/run.py --capture target/editor-offsets.csv
cargo test --locked -p glassloom --lib editor:: -- --test-threads=1
```

These measurements isolate CPU work using synthetic requests. They exclude the platform transport, text shaping, input devices, drawing and presentation. Windows and Linux performance, screen reader behavior and end-to-end interaction latency require separate measurements.

## AppKit replay

On the same Mac at 2× scale, the [AppKit replay](../../../scripts/compare-edit-appkit) checked direct text input and accessibility calls in the Trail notes example. macOS reported the active window as occluded. The first unassisted run failed at the initial selection and the direction test timed out. A temporary test helper called the view's `displayLayer:` on the main queue every 50 ms while occluded to let the window process updates. The transport, controls and assertions remained unchanged.

With assisted redraws, all seven AppKit ranges and rectangles matched the [previous recording](../text-ranges/appkit.json) exactly. Each rectangle also matched the corresponding accessibility frame. Marked text insertion, cancellation, commit, substring clipping and caret placement after an emoji passed. The [direction replay](../../../scripts/compare-edit-direction) reproduced the [recorded](../text-cells/input.json) bidirectional caret positions, wrap boundaries and ligature widths. These replays establish geometry and editing behavior with synthetic input. They leave unassisted frame delivery and physical keyboards unverified.
