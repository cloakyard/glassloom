# Keep a new focus owner when a finger lifts

Begin on A, drag to C and let the application focus B before lifting. The old contact could still select C and pull focus away from B. A tab dock or dock picker could also steal focus from another editor even though the dock had never received focus.

The [dock controller](../../../ports/web/editor-dock.mjs) now observes focus changes during a touch or pen hold. It listens in the document and in the dock’s shadow root, since a change inside one shadow tree may stay local. The listeners end before a successful lift moves focus. Suppressing the compatibility mouse press prevents a cancelled tap from reclaiming focus. The [segmented picker](../../../ports/web/picker.mjs) distinguishes the initial press focusing the current tab stop from a later handoff to a different radio.

## Results

The [baseline](before.json) used Web module `glassloom-08945b6ecbdc42c4`. The [revision](after.json) used `glassloom-9a0efc4583968844`. Each started on A. A stale commit means the old release selected C after a new control took focus.

| Control | Focus interruptions | Stale commits before | Stale commits after |
| --- | ---: | ---: | ---: |
| Tab dock | 192 | 192 | 0 |
| Dock picker | 192 | 192 | 0 |
| Segmented picker | 192 | 48 | 0 |
| **Total** | **576** | **432** | **0** |

In all 576 revised cases the pressed state cleared before lift, focus stayed where the application put it and the bound selection stayed on A. Both builds committed C once in all 144 uninterrupted gestures. A fresh tap on B then succeeded once in all 720 cases per build.

The [replay](../../../site/scripts/test-selection-handoff.mjs) ran on December 29, 2026 on an Apple M2 Max with macOS 27.3.1 (26C91). Chromium 161.0.8219.4 received emulated touch through the browser input queue. In that subset stale commits fell from 72 of 96 interruptions to zero. WebKit 27.2 and Firefox 162.0.1 received synthetic touch. All three engines received synthetic pen input. The 390 × 844 viewport at 2× used light left-to-right with standard motion and dark right-to-left with reduced motion, in the document and an open shadow root. Physical input, native SwiftUI focus handoffs and spring timing remain unverified by this test.

Each row covers a stationary press or drag. The application focuses B (`choice`), another field (`editor`), that field and then the original input (`back`), or a field outside the host (`outside`). The control case keeps focus unchanged (`keep`). The `held` flag records the pressed state after that move. The `lift` and `retry` arrays give the selected ID, focused ID and list of changes.

## Repeat

Install the [browser dependencies](../../../docs/agent-inspection.md#first-replay), then run the replay and the existing picker and tab regressions from the project root.

```sh
node site/scripts/test-selection-handoff.mjs
node site/scripts/test-picker-interruptions.mjs
node site/scripts/test-tab-focus.mjs
```

All three accept a versioned module directory from an extracted Web package. For the first command only, append `--baseline` after the directory to record a previous build with stale releases. Fresh retries must still pass.
