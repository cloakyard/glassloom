# Keep the calendar on the page the user chose

Start a horizontal swipe on January 31, then press the arrow key to move to January 30 before lifting the finger. The old calendar jumped to February 29 on release. A held tap could also select January 18 after the host disabled that day.

The shared [date and multi-date controller](../../../ports/web/calendar.mjs) now ends a held gesture when a keyboard command or a host `reveal()` takes over. It watches focus, the position and size of the grid, reading direction and the original day button during the press. It checks the final sample before release so moving and restoring a button in one task cannot revive the tap. If a focus handler loads a replacement selection, the old tap no longer sends that value to the new callback.

A vertical turn cancels paging even if the final point is horizontal. The [replay](../../../site/scripts/test-calendar-handoff.mjs) sends that turn in separate events and as one coalesced packet. It also checks a diagonal tie, a vertical start and an unrelated pointer ID. Disabled calendars leave horizontal panning available to their enclosing scroll pane.

## Results

The [baseline](before.json) used Web module `glassloom-6aea22b6140638f7` and the [revision](after.json) used `glassloom-b94cf752001dc877`.

| Check | Baseline | Revision |
| --- | ---: | ---: |
| Unintended month change after navigation, focus transfer, scrolling, resizing or mirroring | 144/144 | 0/144 |
| Unintended month change after a vertical turn | 24/24 | 0/24 |
| Unwanted change callback after a disabled, remounted or redirected tap | 64/64 | 0/64 |
| Old tap published a replacement value loaded by a focus handler | 16/16 | 0/16 |
| Other gesture cases meeting expectations | 116/116 | 116/116 |
| Scroll pane and calendar responding on the intended axis | 12/16 | 16/16 |

In the [Chromium touch subset](after.json), the scroll pane could move on both axes. Vertical swipes scrolled the pane. Horizontal swipes paged the calendar while the selected value stayed on January 31. Setting `swipe: false` or disabling the calendar let the pane scroll horizontally instead. All four disabled configurations blocked that scroll in the baseline.

The test ran on December 29, 2026 on an Apple M2 Max with macOS 27.3.1 (26C91). Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 received synthetic touch PointerEvents and browser-routed keyboard input. Chromium also received 92 emulated touch gestures through the browser input queue, including the 16 scroll checks. The 390 × 844 viewport at 2× used light left-to-right with standard motion and dark right-to-left with reduced motion. Each configuration exercised single and multiple selection. Physical touch, WKWebView on the iOS and iPadOS simulators and native SwiftUI gesture timing remain unverified in this replay.

Each case records the cursor, selected dates, focus and change callbacks. All 364 cases outside the scroll pane matrix also required a fresh synthetic swipe to reach February 29 without changing the value or notifying the host. Those retries passed in both builds.

The replay also sent 36 commands with `aria-disabled="true"` on the parent. Playwright sent arrow keys and the month and day buttons received programmatic clicks. The baseline moved the cursor on all 12 arrow commands and all 12 month button activations. The revision ignored all 36 commands while disabled. All 36 worked after re-enabling the parent.

## Repeat

Install the [browser dependencies](../../../docs/agent-inspection.md#first-replay) and run the contact tests and existing keyboard work checks from the project root.

```sh
node site/scripts/test-calendar-handoff.mjs
node site/scripts/test-calendar-work.mjs
```

Append a versioned module directory to test an extracted Web package. For an older build, add `--baseline` after the directory to record the first gesture without grading it. Fresh swipes must still pass.
