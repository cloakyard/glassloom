# Variable stacks and grids on macOS

The [desktop reader](../../../../crates/glassloom/src/collection.rs) now accepts a retained index of row heights or column widths. Vertical and horizontal collections use the same jump, clipping and input handling. A host can keep one `GlassTrackSizes` across frames, including changes to the viewport, gaps and pinned bars. Changing a measurement or regrouping items into different rows requires a new index.

On December 29, 2026 the [hidden GPUI fixture](../../../../reference/interaction/StackReader.rs) used Apple M2 Max Metal on macOS 27.3.1 (26C91), 2×, standard contrast and transparency, and standard motion. The test set each process’s appearance locally. GPUI activation was simulated. The [SwiftUI stacks](../../../../reference/interaction/StackReader.swift) ran in an active key window on the same OS. The [SwiftUI grid](../../../../reference/interaction/LazyGridReference.swift) used ImageRenderer for the tiles and an active window for the fields.

## Measured results

| Comparison | Observations across Light and Dark |
| --- | --- |
| Vertical and horizontal stacks | All 14 complete 344 × 240 pt images matched the [native frames](../swiftui) within one sRGB level per channel after profile conversion. The two strips used 48, 72, 56 and 80 pt tracks with 8 pt gaps. All 28 GPUI mouse clicks reached the same item as SwiftUI. |
| Vertical and horizontal grids | All 24 distinct tile images matched [SwiftUI](../../lazy-grid/swiftui) exactly across two, three and four lanes and both layout directions. The four-lane images returned at the end of each sweep. All 64 clicks hit the first or last tile as requested, including the ragged last track. |
| Editing during layout changes | 48 checkpoints matched the recorded SwiftUI accessibility field bounds, focus and values. The first edit narrowed each grid from four lanes to two. A nearest-edge reveal kept Name focused and the draft intact. GPUI traversal moved to City and back. Both fields kept their text. The SwiftUI field reference uses Light for both comparisons. |
| Pinned edges | All 48 offsets matched the calculated viewports. The strips kept a 32 pt start bar and 44 pt end bar. Each axis centered item 5 at 298 pt, reached 980 pt at the end, moved to 712 pt and revealed item 8 at 576 pt. Both reading directions returned to zero. |
| Interrupted jumps | All 20 interruptions stopped the spring. These covered a click, a 16 pt wheel input, replacement by an immediate jump, explicit stop and a left-arrow key while editing. The wheel applied exactly its own distance. |

The [Light](light.json) and [Dark](dark.json) measurements contain the actual control rectangles, focus state, edits, hit indices, motion samples and interruption offsets. Each GPUI field used its real text input handler with direct replacement. Initial focus and forward and backward traversal were dispatched through GPUI. The native reference used an accessibility focus action and keyboard input. The missing-key case leaves the reader unchanged when the host cannot resolve a key. A direct jump to a removed numeric index still clamps to the last item.

## Motion and work per frame

The smooth jump moved 260 pt on each axis. The [grader](../../../../scripts/verify-desktop-reader.py) compared 176 GPUI layout offsets to the interpolated SwiftUI observations from the [Light](../swiftui/light.json) and [Dark](../swiftui/dark.json) sweeps. It uses the request time as zero and includes the final stationary frames. The spring uses the same 350 ms response as the Web reader. All four traces arrived at 260 pt. The largest absolute error was 5.734 pt on the Light horizontal strip. These are layout samples from hidden GPUI redraws, with no drawable presentation timing.

The shared index accumulates lengths once. Anchor lookup uses direct indexing. Two binary searches bound visible tracks, then painting visits only intersecting lanes. Previously a clipped grid scanned each lane of each visible track. The [Rust tests](../../../../crates/glassloom/src/collection.rs) check a 100,000-track lower bound in at most 17 comparisons, compare visible cells to a linear scan over fractional boundaries, and exercise oversized, empty and partially filled tracks. The existing equal-size path still uses arithmetic. These measurements do not quantify frame time.

## Scope and reproduction

This study covers measured stacks and grids with explicit sizes and fixed pinned insets. Textual accessibility announcements, VoiceOver, system focus transfer, live Reduce Motion changes, physical touch, variable-size sticky section transitions, estimated sizing, automatic prefetching and the new Windows and Linux behavior remain unverified. The grid swatches use equal sizes for the SwiftUI comparison. Mixed grid lengths have Rust geometry tests. The stress and interruption checks use expected geometry and input outcomes. The pixel comparison isolates layout from glass optics.

Run the first command from the project root with NumPy and Pillow to reproduce [the scores](results.json). The second requires the macOS inspector toolchain and a fresh output directory.

```sh
python3 scripts/verify-desktop-reader.py
python3 scripts/verify-desktop-reader.py --capture target/desktop-reader
```
