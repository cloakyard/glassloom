# Web selection through a partly covered dock

A dock should keep its current selection if another surface covers the destination before lift. A user can still choose the exposed half of the same button. The [dock and segmented picker replay](../../../site/scripts/test-dock-occlusion.mjs) tested both halves on December 30, 2026 on macOS 27.3.1 (26C91), M2 Max. Playwright ran Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 headlessly at 390 × 840 CSS pixels with normal and reduced motion.

| Observation | [Original](before.log) | [Updated](after.log) |
| --- | ---: | ---: |
| Covered releases that changed selection, synthetic pointer input | 416 / 576 | 0 / 576 |
| Covered releases that changed selection, browser mouse and Chromium touch | 34 / 48 | 0 / 48 |
| Exposed releases that committed exactly once | 1,728 / 1,728 | 1,728 / 1,728 |
| Fresh drags that committed after the obstruction was removed | 160 / 576 | 576 / 576 |
| Reversals that completed with a focused picker, browser mouse | 16 / 24 | 24 / 24 |
| Ordinary clicks that committed with a focused picker | 24 / 24 | 24 / 24 |

The pointer replay covers tab docks, dock pickers and segmented pickers in both writing directions, in a document and inside a closed shadow root. It sends touch and pen taps, then touch, pen and mouse drags with and without reversal. A blocking element covers the left half immediately before release. Three additional cases use the exposed right half, a pointer-transparent overlay or an overlay removed before lift. A failed original release could already leave the destination selected, preventing a fresh change on retry.

The [shared hit test](../../../ports/web/editor-dock.mjs) checks the button under the release and follows the shadow hosts out to the document. In Firefox a shadow root alone could still return its internal button when the outer page covered it. The dock keeps its cached geometry on moves. The extra hit test runs only for a possible commit. The [grip replay](../../../site/scripts/test-tab-grip.mjs) recorded zero new bounds reads or invalidations across 8,640 small movements on stationary holds.

The browser-routed runs deliver mouse drags in all three engines and touch drags through Chromium's input protocol. A second mouse sequence starts with keyboard focus on the selected radio, moves to the last choice and reverses to the middle one. WebKit previously blurred the radio to the document on mousedown and cancelled all eight grips. The dock picker now preserves focus during the press, like a segmented picker. Successful release still transfers focus to the new choice.

The replay checks browser input, focus and selection. Physical touch and pen delivery, screen reader announcements, SwiftUI visual comparisons and displayed frame timing remain unverified by this study.

The [held lens replay](motion/README.md) also tests changing Reduce Motion outside either end of a tab row, followed by cancellation, release or re-entry.

## Repeat

From a checkout with the site's dependencies and Playwright engines installed, use the previous Web sources for the baseline. The first command group prints observed outcomes without enforcing the updated counts. The final two commands enforce the regression limits.

```sh
before=$(mktemp -d)
git archive 5b7701d72 ports/web | tar -x -C "$before"
node site/scripts/test-dock-occlusion.mjs "$before/ports/web" --baseline
node site/scripts/test-dock-occlusion.mjs
node site/scripts/test-tab-grip.mjs
```
