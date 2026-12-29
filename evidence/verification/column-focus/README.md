# Navigation column focus and the next keystroke

When a selected row’s focus handler moved the insertion point to an editor, [navigation columns](../../../ports/web/navigation-columns.mjs) continued down the fallback list. The first keystroke went into a different field. A host opening another column could get two notifications for the same destination. A destroyed view could still send a change.

The controller now records when a target receives focus. It stops trying fallbacks after that arrival, even if the host immediately returns to the original field. If the target cannot receive focus, the initial field remains available. After focus handling, the controller checks that the requested column is still current and the view is still mounted before notifying the host.

| Where the next “Q” should appear | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Title editor in the destination column | 0/9 | 9/9 |
| Notes field outside the columns | 0/9 | 9/9 |
| Original filter after a focus redirect | 0/9 | 9/9 |
| Sidebar filter after the host opens the sidebar, with one notification | 0/9 | 9/9 |
| Editor after the host destroys the controller, with no notification | 0/9 | 9/9 |
| Initial field when the preferred row cannot take focus | 9/9 | 9/9 |

The [replay](../../../site/scripts/test-column-focus.mjs) ran on macOS 27.3.1 (26C91) using Playwright keyboard input in Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. Each browser exercised regular DOM, open shadow roots and closed shadow roots. The fixture invokes `show("detail")` in an 800 CSS px host, types one character and checks the active element, the input receiving the character and the exact sequence of column notifications.

The earlier module was `glassloom-08945b6ecbdc42c4`. The updated local Web build was `glassloom-5aa917d1fce7e743`. The revised run also passed the [17 shared layout cases](../../../crates/glassloom/tests/navigation-columns.json) and the [resize, restoration and cleanup checks](../../../site/scripts/test-navigation-columns.mjs) in each browser. These tests cover keyboard behavior and DOM focus. Screen reader speech, assistive gestures, physical keyboards and a matched SwiftUI comparison remain unverified.

From the repository root with the site’s Playwright dependencies installed, point `PACKAGE_DIR` at the extracted Web package directory and run

```sh
node site/scripts/test-column-focus.mjs "$PACKAGE_DIR"
```

Append `--baseline` to record the earlier behavior without requiring the new assertions.
