# Tree selection, scrolling and editor focus

In a 128-row [Web tree](../../../ports/web/collections.mjs) scaled vertically to 75%, pressing End selected the final folder but left its bottom edge 1,410 local CSS pixels below the viewport. The tree had added a distance measured on the screen directly to its local scroll offset. It now converts the distance and the final row height into local units before scrolling. The same conversion lets a shortened tree drop the extra space below its last row.

Tapping a folder could also start a rename and take focus back before the first character reached the editor. The tree now finishes moving focus before calling the host's change handler. It ignores cancelled events, keys handed to another editor, disabled regions and clicks on replaced nodes that reuse a live key.

## Results

The [replay](../../../site/scripts/test-tree-handoff.mjs) compared Web modules `glassloom-4d8e94c89bc4dd3d` and `glassloom-6548ccd43a96853a`. Each scenario ran in both reading directions in ordinary DOM and open and closed shadow roots across three engines.

| Expected outcome | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Keep the cursor visible during navigation, reorder and removal, preserve manual scrolling and clear the final inset | 18/126 | 126/126 |
| Type into Rename following a tap, click or Down Arrow | 18/54 | 54/54 |
| Leave the selection unchanged after a capture listener transfers focus | 0/18 | 18/18 |
| Ignore cancelled clicks and key presses | 0/36 | 36/36 |
| Ignore activation under an ARIA-disabled host | 0/36 | 36/36 |
| Ignore a removed node inserted again after replacement | 0/18 | 18/18 |
| **Total** | **36/288** | **288/288** |

Each scroll sequence samples 14 cursor positions. The test covers vertical scales of 0.75, 1, 1.5 and 2 with horizontal scale 0.85, and CSS zoom of 0.75, 1.25 and 2. After the fix the largest measured overflow was zero. The final gap measured 10 local CSS pixels under transforms and 9.333 to 10.667 with zoom. No surrounding page scrolled. All 72 previously retained insets cleared when the tree shrank to two rows.

The tree records visible positions while rendering and reads the writing direction only for horizontal arrows. Dispatching 100 unrelated letter keys in each scroll sequence caused 12,600 explicit calls to `getComputedStyle(tree)` before and zero after. This measures calls from JavaScript. It does not measure layout time or frame rate.

## Reproduce

Install the [browser dependencies](../../../docs/agent-inspection.md#first-replay) and set `PACKAGE_DIR` to a Web build or extracted package containing one versioned module directory. From the repository root run both checks.

```sh
node site/scripts/test-tree-handoff.mjs "$PACKAGE_DIR"
node site/scripts/test-collection-parity.mjs "$PACKAGE_DIR"/glassloom-*
```

Append `--baseline` to the first command to record an older build without failing on previous behavior. The collection parity run passed in light and dark appearances. The existing collection consumer checks also passed in all three engines.

The December 29, 2026 replay used macOS 27.3.1, Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. The viewport was 600 × 820 CSS pixels at 2×. The test used synthetic keyboard sequences for geometry, Playwright keyboard and emulated touch for focus transfers, and programmatic clicks. Physical touch, spoken feedback and native visual parity remain unverified by these tests.
