# Search suggestions, keyboard focus and interrupted edits

A touch on Lagoon could submit Lake after the list changed order. Return could also submit a suggestion that the host had disabled or removed. The [Web control](../../../ports/web/search.mjs) now associates each displayed option with its record and invalidates that association when suggestions refresh. Arrow keys follow the visible order and skip unavailable rows. If the current option becomes unavailable, Return closes the list and leaves the query intact.

A Clear button can hide itself and still return focus to Search. If its callback moves focus to another editor or removes the controller, the next keystroke stays with the new editor. A Clear button inside a form no longer submits it.

## Reproduction results

The [focused replay](../../../site/scripts/test-search-handoff.mjs) compares Web modules `glassloom-bd75b24f1af5aa2a` and `glassloom-61802b96f3b89be8`. Each case checks the query, submitted record IDs, highlight notifications, focus, typed text, list selection, active descendant and form submissions. Counts include ordinary DOM and open and closed shadow roots.

| Expected outcome | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Cancel Return after removal, replacement, disabling a highlighted row or making its list inert | 0/36 | 36/36 |
| Ignore Return transferred to another editor and stop callbacks after teardown | 0/18 | 18/18 |
| Skip unavailable rows in both directions and leave a disabled list unselected | 0/27 | 27/27 |
| Follow the displayed record after reordering nodes or the original data array | 0/27 | 27/27 |
| Ignore a reinserted old option and hidden or disabled activations | 0/27 | 27/27 |
| Accept a click on a nested label | 0/9 | 9/9 |
| Clear in a form while honoring a redirect, teardown or hidden button | 0/27 | 27/27 |
| Accept an ordinary highlighted completion with Return | 9/9 | 9/9 |
| **Total** | **9/180** | **180/180** |

Across these cases, unwanted submission callbacks fell from 81 to zero and wrong record IDs from 45 to zero. All 36 letters sent after a focus transfer reached the intended field, up from nine. No form submit event fired after Clear, down from 27. The fixture cancelled outgoing form submissions.

The [existing Search sequence](submission.json) passed in all three engines, including composition and recovery after refreshing the provider. All 72 [scaled layouts](scale.json) passed with both reading directions and motion settings. The [control checks](controls.txt) also passed, including changing scope around unavailable radio buttons.

## Run locally

Install the [browser dependencies](../../../docs/agent-inspection.md#first-replay) and set `PACKAGE_DIR` to an extracted Web package or a Web build directory. Run from the repository root.

```sh
node site/scripts/test-search-handoff.mjs "$PACKAGE_DIR"
GLASSLOOM_WEB_PACKAGE="$PACKAGE_DIR" node site/scripts/test-search-parity.mjs
node site/scripts/test-search-scale.mjs "$PACKAGE_DIR"/glassloom-*
node site/scripts/test-control-input.mjs
```

Append `--baseline` to the first command to record observations on an earlier build. The control checks use the local source tree.

The December 29, 2026 run used macOS 27.3.1, Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. The focused replay used browser keyboard events, emulated touch and programmatic clicks at 390 × 844 CSS px. Native timing, physical touch, spoken feedback and real input method windows require separate checks.
