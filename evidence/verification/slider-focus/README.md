# When keyboard focus leaves a Web slider during a drag

A user drags a media timeline from 50 to 85 and presses End while still holding the thumb. The application moves focus to another control as the drag ends. Previously the old timeline could seek to 100 even after the button had focus. Returning focus to the slider in the same callback could trigger the same jump.

The [range controller](../../../ports/web/slider.mjs) now cancels the key and rolls the preview back when focus leaves during this handoff. It also handles a later listener on the same keydown. If the application replaced the track or remounted the control, that update takes precedence over rollback. An ordinary pointer release can still move focus and commit the preview once.

## Browser replay

The [test](../../../site/scripts/test-slider-focus.mjs) ran on December 29, 2026 on an Apple M2 Max with macOS 27.3.1 (26C91). It used Playwright mouse and keyboard input in Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1, plus Chromium emulated touch through the browser input queue. The 390 × 844 viewport at 2× ran in light left-to-right with standard motion and dark right-to-left with reduced motion. Both the plain range with managed mouse dragging and the media slider used the same test.

The [baseline](before.json) uses Web module `glassloom-97ff7e53f88a270e`. The [revision](after.json) uses `glassloom-08945b6ecbdc42c4`.

| Expected behavior | Baseline | Revision |
| --- | ---: | ---: |
| Focus moves during a drag, preview rolls back and no seek fires | 0/96 | 96/96 |
| End with unchanged focus commits once, including at the upper limit | 32/32 | 32/32 |
| Moving focus on ordinary pointer release commits the preview once | 16/16 | 16/16 |
| A replacement value of 35 survives without a stale seek or rollback | 16/16 | 16/16 |
| A fresh drag to zero commits once | 160/160 | 160/160 |

The six interruption cases cover focus leaving, leaving and returning, and leaving at the upper limit. Each runs both inside `onEnd` and later in the same keydown. For each cancelled media edit the test checks that the raised glass cleared and the thumb came back to the center within 0.1 CSS px. The existing [ownership tests](../slider-web/README.md) also reproduced the archived result for unchanged and replaced controls.

These are Web input checks. Physical touch, screen reader announcements and native SwiftUI behavior during this callback remain unverified.

## Repeat

Install the [browser dependencies](../../../docs/agent-inspection.md#first-replay) and run from the project root.

```sh
node site/scripts/test-slider-focus.mjs
node site/scripts/test-slider-ownership.mjs
```

Append a versioned module directory to check an extracted Web package. To record an older build, add `--baseline` after that directory. This skips grading its first edit while still requiring a successful subsequent drag.
