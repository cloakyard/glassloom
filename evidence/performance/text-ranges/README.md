# macOS text range geometry

The [AppKit peer](../../../crates/glassloom/src/editor/mac.m) looks up
the first UTF-16 cell that can overlap the requested range, then unions
only overlapping cells. The [Rust snapshot](../../../crates/glassloom/src/editor/mac.rs)
keeps logical order even across a visual reversal or clipped gap. A live
insertion uses the actual caret at a wrap boundary.

On December 27, 2026, the [standalone test](../../../reference/interaction/TextCellRanges.m)
matched all 9,984 combinations of range and visible cells on an M2 Max
running macOS 27.3.1 (26C91). It also passed with address and undefined
behavior sanitizers. The [AppKit client](../../../reference/interaction/TextInput.m)
and accessibility peer agreed within one point on all seven
[marked text, wrapped line and insertion queries](appkit.json) in the live
mixed-direction editor.

## Cost of a short query near the end

Across [five runs](timing.txt) the median cost per query fell from
55,455.2 ns to 79.8 ns. Each run issued 512 queries of three UTF-16
units near the end of 32,768 synthetic cells. The linear baseline caches
the cell count. Full-document queries still visit all cells. These timings
exclude accessibility service calls, screen conversion, rendering and
VoiceOver speech.

```sh
mkdir -p target
xcrun clang -O2 -fobjc-arc -framework AppKit reference/interaction/TextCellRanges.m \
  crates/glassloom/src/button_access.m -o target/text-cell-ranges
target/text-cell-ranges
./scripts/compare-edit-appkit
```
