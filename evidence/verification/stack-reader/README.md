# Scrolling to a named item in a variable-size stack

Moving the active editor from index 1 to 9,800 used to unmount it. Moving it back created a new field without its draft. The [reader](../../../ports/web/collections.mjs) now locates the focused key before updating the data. When its position changes, the reader adjusts the scroll offset to keep the editor visible. An unchanged field can remain partly clipped after a manual pan. Explicit jumps and updates with `preserveOffset: true` can still take the field out of view. Store drafts by key if they should survive unmounting.

For a single lane, the new `itemSize(item, index)` option supplies each row's height or column's width in CSS pixels. The reader accumulates the sizes and gaps while building the key index on mount or update. It then resolves an item's position directly and finds the visible range with two binary searches. Uniform tracks still use simple arithmetic. A 10,000-item stack mounted at most five cells in the measured 240 px viewport and made no more size queries during 30 scroll and jump checks.

## Comparisons

The runs used macOS 27.3.1 (26C91) on an M2 Max on December 29, 2026, with Xcode 27.3. The [SwiftUI reference](../../../reference/interaction/StackReader.swift) showed a LazyVStack and LazyHStack in an active 344 × 240 pt window at 2×. Each contained 16 keys such as `row / [5] #水`, a repeating sequence of 48, 72, 56 and 80 pt lengths and an 8 pt gap. The [browser test](../../../site/scripts/test-stack-reader.mjs) used the same geometry in Chromium 161, Firefox 162 and WebKit 27.2 at 2×.

| Check | Recorded result |
| --- | --- |
| Leading, centered, final, start-aligned, nearest, missing key and restored positions | 42 full-window images within one sRGB level per channel of SwiftUI after profile conversion, across light and dark appearances |
| Click in each strip after every jump | 84 of 84 keys matched the native mouse events. Browsers used mouse in light appearance and emulated touch in dark appearance. |
| Focus, labels, enabled state, values and field bounds | All 36 browser checkpoints matched the [vertical](swiftui/vertical.json) and [horizontal](swiftui/horizontal.json) AX recordings. The native client focused Name, typed A, pressed Tab, typed B and pressed Shift-Tab. |
| Move the editor away and back, both axes and reading directions | [Earlier fixed tracks](before.json) at `6cc8febdf` retained focus, DOM identity, draft and backward selection on 0 of 24 moves. [Updated tracks](after.json) at `886c67a80` passed 24 of 24 fixed-size and 24 of 24 variable-size moves. |
| Page Down twice, Page Up, End, Home | 30 of 30 Web selections matched the expected key and active descendant, including its position and size in the full set. |
| Variable tracks, 32 px and 44 px pinned bars, both axes and directions | All 1,464 Web cell bounds matched independently accumulated lengths. All 48 invalid updates left the prior cells intact. Inserting a row and changing 177 preceding lengths preserved a 13 px offset into the leading key. |

### Motion

The [light](swiftui/light.json) and [dark](swiftui/dark.json) traces record the SwiftUI content offset during a 260 pt centered jump with `.smooth(duration: 0.35)`. The first number in each sample identifies the axis (0 vertical, 1 horizontal), followed by elapsed milliseconds and the offset. Each trace contains 49 observations per axis. The browser replay drove the production spring at the same timestamps using a virtual clock. Across 588 comparisons, the largest difference was 6 logical units. All twelve trajectories reached 260. A separate replay used ordinary browser frames in light appearance. With Reduce Motion enabled in dark appearance the reader jumped immediately.

All 72 browser interruption checks stopped subsequent movement after a synthetic wheel, pointer press, key press, replacement jump, data update or unmount. The replay checks the path and endpoint. It cannot establish display latency or equal presentation timing. Native Reduce Motion, dynamic pinned section headers, automatic size estimation, prefetching, physical gestures and screen reader speech remain open. The pinned bars are fixed viewport insets. The swatches isolate stack geometry and hit routing and do not measure glass optics.

## Reproduce

Install the site dependencies and Playwright browsers, then run from the repository root. For a packaged replay, supply the directory containing the versioned module's `collections.mjs` and `layout.css`. Fresh native measurements require a Mac with Xcode, Screen Recording and Accessibility access. Leave the brief study windows active. The capture script expects a new output directory.

```sh
node site/scripts/test-stack-reader.mjs > target/reader.json
scripts/capture-stack-reader target/native-reader
node site/scripts/test-stack-reader.mjs ports/web target/native-reader > target/reader-current.json
```

To replay the old edit behavior, extract `ports/web` from `6cc8febdf` into a separate folder and run `node site/scripts/test-stack-reader.mjs /path/to/old/ports/web --baseline`.
