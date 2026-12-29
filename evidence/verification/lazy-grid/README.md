# Keeping a grid editor visible during resize

Type a character in Name in the fourth row of a four-column grid. The form narrows to two columns. Name now occupies the seventh row. The [SwiftUI reference](../../../reference/interaction/LazyGridReference.swift) uses a scroll reader to reveal the edited field. The Web grid used to unmount it, transfer focus to the viewport and lose the draft. Its listbox variant kept the selected key but dropped the active descendant.

The [reader](../../../ports/web/collections.mjs) now preserves the leading item where possible, then scrolls just far enough to retain the active field or the focused picker's visible option. A deliberate jump or pan can still take it offscreen. Resizing cells, moving a pinned bar or changing the lane count can reposition a cell without asking the application to refill its editor. Data updates still call the application patch function.

## Measurements

The [previous build](before.json) used source from `3258bd479`. The [revised build](after.json) used the reader at `595449fae`. The [test](../../../site/scripts/test-lazy-grid.mjs) ran on macOS 27.3.1 (26C91), Apple M2 Max with Xcode 27.3 (27C47), on December 29, 2026. Chromium 161, Firefox 162 and WebKit 27.2 each ran both axes in both layout directions at 2×.

| Observation | Before | After |
| --- | ---: | ---: |
| Name remained focused and visible after its first edit | 0/12 | 12/12 |
| Focused listbox kept the named option, position and size | 0/12 | 12/12 |
| Editor kept its draft and backward selection through five lane changes | 0/12 | 12/12 |
| Editor stayed mounted when the viewport length fell from 200 to 96 px | 0/12 | 12/12 |
| Explicit jump to index 9,800 moved focus to the viewport | 12/12 | 12/12 |
| Application patch calls across the five lane changes | 720 | 192 |
| Newly created cells across the same changes | 192 | 192 |

The callback drop of 73.3% is a count of work avoided. Frame time was not measured. A separate sequence in a shadow root increased the cell length to 52 px, added 12 px of leading inset and returned to 44 px with no inset. All 36 samples preserved the draft and the selection.

The active native test window received an accessibility focus action, A, Tab, B and Shift-Tab through a process-specific client. [Vertical](swiftui/vertical.json) and [horizontal](swiftui/horizontal.json) recordings include field names, bounds, enabled state, values, focus and system settings. All 72 browser checkpoints matched the two native fields after mirroring the horizontal coordinates in right-to-left layouts. All 96 full grid images matched SwiftUI's sRGB pixels exactly. Offscreen SwiftUI and the browser used 15 colored tiles at four, two, three and four lanes, with a ragged final track. The browser routed 192 mouse clicks in light appearance and 192 simulated taps in dark appearance with reduced motion.

The [iPhone and iPad simulator runs](mobile/README.md) also kept both drafts across 12 edits with the software keyboard open. Each axis received a second character without another tap on the field.

The [collection showcase](../../web/collections.json) separately covers clipped tracks, scrolling and wheel reversal. These results cover equal-size tracks and explicit focus recovery. Mixed item sizes, pinned section transitions, physical touch latency and screen reader speech remain open.

## Reproduce

Install the site dependencies and Playwright browsers. Run from the checkout root. For a packaged replay, pass the extracted module directory containing `collections.mjs`. For fresh SwiftUI measurements, grant Accessibility to the client and leave the two brief test windows active. The output directory must be new.

```sh
node site/scripts/test-lazy-grid.mjs > target/grid-replay.json
scripts/capture-lazy-grid target/native-lazy-grid
node site/scripts/test-lazy-grid.mjs ports/web target/native-lazy-grid > target/grid-current.json
```

To observe the earlier failures pass a checkout of the old Web module as the first argument and append `--baseline`. The normal replay rejects missing editors, stale active descendants, wrong positions, overwritten drafts and extra application patches.
