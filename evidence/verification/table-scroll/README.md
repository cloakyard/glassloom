# Keeping the insertion line under a drag

A user holds a table row while the app scrolls. The insertion line used to stay put as new rows moved underneath it. Dragging to the lower edge then scrolled from the original offset and could move the row hundreds of pixels away from the intended position.

The [table controller](../../../ports/web/table-input.mjs) now updates the line when the body scrolls, even with a stationary pointer. It checks the actual offset again before an animation frame or a release. It keeps fractional travel between frames and preserves the original position for Escape. Horizontal movement across the same gap leaves the line visible and no longer schedules edge scrolling.

## Browser replay

The [fixture](../../../reference/search-web/TableScroll.html) mounts 1,000 rows with 44 px grips in a 390 × 844 viewport. During a drag of row 0 the host advances 902 CSS pixels, or 20½ rows. The table removes the original row from the DOM. Identity stays with the captured pointer in the viewport.

| Check | [Before](before.jsonl) | [After](after.jsonl) |
| --- | --- | --- |
| Pointer held at y = 291 | Line stayed at 281 | Line moved from 281 to 303 |
| Release at that point | Before row 24 | Before row 24 |
| Continue to y = 436, release after scrolling resumes | Returned to 0–3 px and dropped before row 7 | Advanced past 905 px and dropped before row 27 |
| Escape before release | Restored 0, no move | Restored 0, no move |
| Visibility changes over 90 horizontal moves within one gap | 180 | 0 |

On December 29, 2026 the [browser test](../../../site/scripts/test-table-scroll.mjs) used Playwright mouse and keyboard input on macOS 27.3.1 (26C91), with Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. It compared modules `glassloom-97ff7e53f88a270e` and `glassloom-08945b6ecbdc42c4`. The test computes the expected drop from the release position and scroll offset. The distance covered before release varies with frame timing. Visibility counts measure DOM mutations.

## Simulator touch

The [XCTest](../../../reference/search-web/TableScrollTests.swift) dragged the first grip in WKWebView, then held for 1.1 seconds. Both the [iPhone 17](iPhone-17.json) and [iPad A16](iPad-A16.json) running simulator runtime 27.3 showed the line at 303 and sent one move before row 24. In a second drag the host scrolled during an edge hold. Both continued forward and dropped before row 38. Each trial checked the visible line before release, the move request and dismissal of the line.

These checks cover a host changing the scroll position during an active drag. Physical input, trackpad momentum, screen reader announcements and comparisons with SwiftUI timing remain unverified.

## Repeat the checks

From the repository root with the site dependencies installed, use an empty output directory for the Web build. The last command needs Xcode, the 27.3 simulator runtime and XcodeGen. It creates and removes one simulator at a time.

```sh
node ports/web/build.mjs target/table-web
node site/scripts/test-table-scroll.mjs target/table-web/glassloom-*
python3 scripts/check-webkit-table-scroll --check-recorded
python3 scripts/check-webkit-table-scroll target/table-web target/table-touch
```

## Row pixels after release

On December 29, 2026 the separate [table showcase replay](../../../site/scripts/test-table.mjs) in Chromium 161 on macOS detected eight changed pixels between the first frame after an edge drop and the sample two animation frames later. This occurred in dark appearance at 2× with opaque rendering. The largest channel difference was one level in a 24 × 5 pixel area starting at (50, 320) relative to the table body. The first run retained the diagnostic coordinates only.

Firefox and WebKit passed. Two full Chromium reruns passed at both scales and appearances with [identical reports](chromium-replay.json). A later run reproduced the change at the two top corners of the Surf marker. The [grader](../../../scripts/verify-table.py) continues to require exact agreement. To preserve the first failing run per browser, appearance and scale, set `GLASSLOOM_TABLE_FAILURES` to a fresh directory when running `npm run test:web` from `site` against the running showcase. Compare `edge-drop.png` with `edge-drop-idle.png` before changing the renderer or the test.

### Reproducing the marker change

On macOS 27.3.1 (26C91) we dragged Cascade to the bottom edge with the Playwright mouse in Chromium 161.0.8219.4, using SwiftShader and the opaque toolbar at 2× in dark appearance. The [first](drop/drag-first.png) and [idle](drop/drag-idle.png) captures differed at the same eight pixels. The scroll position stayed at 91 CSS pixels and the label boxes stayed fixed. Changing just the compositor hint on the scroll body reproduced both images byte for byte.

The regression test keeps the original capture pair, then applies a temporary `will-change: transform` to the body and to the tracks separately. It compares the entire 1,120 × 472 pixel body with the first frame, including all markers, clipped rows and the scroll gutter. The test changes no row data or focus. The [prior first frame](drop/prior-first.png) differed from the [body layer sample](drop/prior-body.png) at the same eight pixels. This reproduces the symptom without relying on the browser's choice of when to promote a layer.

The [showcase](../../../site/src/pages/showcase/table.astro) now uses one SVG mask at the same 12 × 12 size and 3 px corner radius as the SwiftUI marker. The browser applies the row color through that mask. No row requires a permanent compositing hint. The [new first frame](drop/after-first.png), idle sample and both layer samples had identical SHA-256 hashes. The [record](drop/frames.json) stores each distinct PNG once. Compare frames within each run since the shorter drag and full column replay have different column widths.

Chromium 161, WebKit 27.2 and Firefox 162 passed the table replay in both appearances at 1× and 2×. We also disabled the mask feature query in the served stylesheet. All three browsers retained the first marker’s center color of (242, 46, 16) and fell back to a 3 px CSS radius. The original intermittent difference may still occur on a browser without masks. This comparison covers Playwright input and browser screenshots. Physical touch, pen input and display timing remain open.

### Touching a command during reveal

A supplementary Chromium run passed the drop comparisons but failed the immediate menu dismissal check. That run did not record the command or event timing. Two separate runs passed. We reproduced the same failure by tapping a command whose center was already inside the expanding menu while the text was still transparent. This is a plausible explanation for the original failure. Its precise trigger remains unknown.

The [touch test](../../../site/scripts/test-table-touch.mjs) now pauses the Chromium reveal for Dawn at 130 ms. A [trusted tap](drop/touch-ink.json) reached Add to selection at zero opacity. The [menu](../../../ports/web/menu-motion.mjs) rejected it, the selection stayed on Cascade and the menu remained open. The test resumed the reveal and tapped the same command once its text was visible. The menu closed immediately and the selection included both rows. The click listener in the trace runs before suppression, so the selection and open state establish whether a command ran.

Ordinary command taps now wait for positive text opacity before touching the item. The dismissal assertion runs immediately afterward. Chromium 161, WebKit 27.2 and Firefox 162 each produced the same selection, order and cancellation results as their earlier passing runs. We also deliberately blocked Add to selection in a separate check. The dismissal assertion identified Dawn, the open menu and focus on the command. These are simulated gestures on a 390 × 844 Web viewport at 2×. Physical touch timing remains open.
