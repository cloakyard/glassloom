# Focus and selection in virtualized Web pickers

A jump to item 10,000 made the [picker](../../../ports/web/collections.mjs) call the app's `onRangeChange` handler while the jump was still in progress. If the app shortened the list to eight rows, the picker then called `onChange` with the missing item. It could also overwrite a newer selection or call a handler after teardown.

The picker now checks whether the request and its key are still current before committing. A superseded jump returns `false`. A touch or pen press ends when another field takes focus, including within a shadow root. Keyboard input requires actual list focus. The [consumer test](../../../site/scripts/test-collection-consumer.mjs) now explicitly focuses the remounted picker before sending Page Down.

## Results

The [replay](../../../site/scripts/test-lazy-picker-handoff.mjs) compared extracted preview `glassloom-cd2cf9068a881c56` with Web build `glassloom-8abad8d4e8fe9029`. Each case used 10,000 items in a three-lane grid. Both scroll axes and reading directions ran in ordinary DOM and open and closed shadow roots. The host scaled the horizontal axis to 75% and the vertical axis to 125%.

| Expected outcome | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Cancel a jump after truncation, a newer selection or teardown | 0/108 | 108/108 |
| Ignore a retired cell with an index beyond the shortened list | 0/36 | 36/36 |
| Respect focus changes during a key, click or touch and ignore keys with focus on the body | 0/144 | 144/144 |
| Honor cancelled clicks and key presses | 0/72 | 72/72 |
| Leave disabled hosts, cells and offscreen destinations unselected | 0/108 | 108/108 |
| Preserve composition including a process key and an unmarked intermediate event | 0/108 | 108/108 |
| Tap to rename and navigate with arrows, End, Home and Page Down | 72/72 | 72/72 |
| **Total** | **72/648** | **648/648** |

All 36 taps that started a rename delivered the next letter to the editor. The same letter reached the editor in all 36 interrupted presses, up from zero. Retired cells no longer raised exceptions. The 72 disagreements between selection and the accessible active option disappeared. Unrelated keystrokes caused zero direction queries across 3,600 dispatches, down from one per event. This counts calls to `matches(":dir(rtl)")` and does not measure frame time.

### Native End scrolling

Replaying [the intermediate ZIP](disabled-end.jsonl) `glassloom-89e6c7f95707ad2f` exposed a timing issue. The picker under an ARIA-disabled host ignored End but the browser still scrolled. An immediate sample could see the original option before the browser moved it outside the mounted range. By the second animation frame 20 of 36 cases had lost the accessible active option across Chromium, Firefox and WebKit.

The focused disabled picker now cancels the browser default for its navigation keys. The replay checks both the cancellation and the scroll offset after two animation frames. In two complete runs all 36 disabled cases kept the initial option mounted at offset zero.

### Focus after teardown

On macOS 27.3.1 the previous measurement sampled eight of 36 teardown cases differently across two builds. WebKit and Firefox sometimes still returned the list as the active element immediately after its temporary tabindex was removed. The fixture starts with a nonfocusable list host. It now checks synchronous role, tabindex, orientation, active descendant and pressed-state cleanup, then requires focus on the document body after a paint. A mounted host that was originally focusable can behave differently.

In three runs of the extracted `glassloom-be5c6eb2d8b7393d` package, Chromium 161, Firefox 162 and WebKit 27.2 agreed on all 36 teardown cases per run. Each set of 648 records matched the other two byte for byte. These are scripted browser inputs and focus observations.

## Reproduce

Install the [browser dependencies](../../../docs/agent-inspection.md#first-replay). Set `PACKAGE_DIR` to the extracted Web package or a Web build directory, then run from the repository root.

```sh
node site/scripts/test-lazy-picker-handoff.mjs "$PACKAGE_DIR"
node site/scripts/test-collection-scroll.mjs "$PACKAGE_DIR"/glassloom-*
```

Append `--baseline` to the first command to record a prior build without stopping on the first difference. The existing collection consumer checks including native scroll also passed on all three engines.

The December 29, 2026 run used macOS 27.3.1, Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 at 600 × 820 CSS pixels and 2× density. Playwright drove keyboard input and emulated taps. Scripted events covered the interrupted press, composition boundaries and programmatic clicks. Physical touch, real input method windows and spoken screen reader output remain unverified by this replay.
