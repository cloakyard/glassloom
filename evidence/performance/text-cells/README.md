# Accessible text geometry

The [desktop editor](../../../crates/glassloom/src/editor/access_rows.rs) supplies character geometry to search, text fields and documents. Previously it collected a list of grapheme offsets and a second list of spans for every row. The [Mac peer](../../../crates/glassloom/src/editor/mac.rs) then searched the glyphs or visual cells from the start for every visible leading edge. In a row of 80 ordinary visible glyphs those extra searches visited 3,240 glyphs.

The [shared traversal](../../../crates/glassloom/src/editor/visual/access.rs) sends each span and leading edge together. It consumes the glyph iterator once for ordinary text. For ligatures and bidirectional text it reuses the grapheme stops established during shaping. Forward or reversed source order requires no scratch allocation. Mixed order sorts temporary cell references. The AppKit peer still clips and publishes the resulting geometry in document order. The AccessKit adapters consume the same spans and retain their existing choice of Unicode scalar or grapheme units.

## Measurements

The [paired benchmark](compare.rs) ran on an Apple M2 Max with macOS 27.3.1 (26C91) and rustc 1.101.0, optimized with `-O`. The input was synthetic, with one glyph per grapheme, 7.25 logical pixels per glyph and no user interaction. Latin rows repeat “Wave”. Mixed rows repeat “AאבC” with each pair of Hebrew glyphs in reversed visual order. Clipping keeps the final visible cells. The [raw samples](timing.csv) include all ten cases.

| Row | Visible | Previous median per row | Updated median per row |
| --- | ---: | ---: | ---: |
| Latin, 16 graphemes | 16 | 340 ns | 36 ns |
| Mixed, 16 graphemes | 16 | 531 ns | 61 ns |
| Latin, 80 graphemes | 80 | 1,429 ns | 112 ns |
| Mixed, 80 graphemes | 80 | 3,686 ns | 421 ns |
| Latin, 2,048 graphemes | 80 | 42.74 µs | 2.02 µs |
| Mixed, 2,048 graphemes | 80 | 130.23 µs | 15.05 µs |

Each case alternated the order of the two implementations over ten paired batches. Times are medians of elapsed wall time per traversal within each batch. Both variants reuse the output buffer. The harness models the earlier algorithm at `bcc9ab6a3` and compiles the current visitor directly. It compares source ranges, spans and leading edges before timing and after each batch. The updated path took less time in all 100 pairs.

These numbers isolate cell preparation with pre-shaped input and a compact glyph representation. They exclude font shaping, window coordinate conversion, UTF-16 conversion, assistive service delivery, painting and presentation. Actual keyboard, pointer, touch and screen reader interactions require separate checks. No speedup is inferred for Windows or Linux.

## Repeat

From the project root, after building the locked desktop crate once, run the following commands. The timing script uses the Cargo registry copy of the locked Unicode segmentation library and removes its own temporary build.

```sh
python3 evidence/performance/text-cells/run.py > target/text-cells.csv
python3 evidence/performance/text-cells/run.py --recorded
cargo test --locked -p glassloom --lib editor::visual
```

The [regression tests](../../../crates/glassloom/src/editor/visual.rs) check 384 permutations of visual order and edge direction, zero advances, repeated glyph indices, a missing glyph, tab substitution followed by a mark, joined emoji and ligatures. The Mac library suite passed 460 tests.

## Native geometry checks

In the [Mac replay](input.json), the caret stepped from offset 2 to 5 and back through a right-to-left run. Its x coordinates matched on the return path. The [direction test](../../../scripts/compare-edit-direction) also checked wrapping and ligature stops. In seven [AppKit text input queries](../../../reference/interaction/TextInput.m), the text input client and accessibility API returned identical rectangles for the first line fragment, a hard break and carets inside and at the end of fields. These checks use synthetic text in a live Mac window. Screen reader navigation and speech remain open. The Linux ARM64 library suite passed 464 tests in a container.
