# Cut and Copy after menu dismissal

A WebKit user could select text, open Edit and choose Cut, then find the original selection unchanged. During focus restoration WebKit temporarily reported a collapsed caret at zero. The [text editor](../../../../ports/web/text-editor.mjs) copied it into the document before the [menu](../../../../ports/web/commands.mjs) could check whether Cut was still available. The editor now reads a returning field’s settled selection in a microtask. A host that disables the command during focus restoration can still cancel it.

## Results

The [browser replay](../../../../site/scripts/test-menu-selection.mjs) ran headlessly on macOS 27.3.1 (26C91) on December 29, 2026. Only `text-editor.mjs` differed between the module directories of the two 0.3 Web builds.

| Playwright browser | [Before](before.jsonl) · `glassloom-d411233749c3f088` | [After](after.jsonl) · `glassloom-97ff7e53f88a270e` |
| --- | ---: | ---: |
| Chromium 161.0.8219.4 | 20/20 | 20/20 |
| Firefox 162.0.1 | 20/20 | 20/20 |
| WebKit 27.2 | 8/20 | 20/20 |
| Total | 48/60 | 60/60 |

Each browser exercised a single-line input and a multiline textarea, each in the document and in a closed shadow root. The five cases per field were Cut All, Cut a range, Copy a range, revoke Cut and revoke Copy. The last two disable the command when the field regains focus. All 24 revocations left the text, history and private clipboard unchanged in both builds.

The replay selects everything with the keyboard or extends a selection backward over “Lake” using Shift and Left Arrow. A mouse click opens Edit. Home, Down when needed, and Enter choose a command. The replay checks focus and dismissal, callback count, document and field ranges, Undo after a cut, the exact text pasted at the end through the command set’s private clipboard and Undo after paste. Each case starts with a fresh command set. These tests cover browser mouse and keyboard input. They leave touch handles, composition, the system clipboard and assistive technology unverified.

## Paste between a note and a title

On the same Mac and browser versions, all 12 [original cases](mixed-before.jsonl) failed with `glassloom-be5c6eb2d8b7393d`. All 12 [revised cases](mixed-after.jsonl) passed with `glassloom-34da3d01636d58ea` from the extracted Web ZIP. The original 60 menu cases also passed in both builds. Each browser exercised both Control and Command shortcuts in the document and in a closed shadow root.

The test copies a note containing a line break, a two-unit UTF-16 character and a tab. It pastes over the underscore in `a_b` and types X with Playwright. Previously the input dropped the newline while the model retained it. X landed after the final b. Now the private Paste command turns line breaks and tabs into spaces before recording the edit, matching the [Rust editor](../../../../crates/glassloom/src/editor.rs). X lands before b. Two undos and a redo restore the exact text and range. Pasting into the note still preserves its line breaks and tabs.

The same cases replay input-method boundaries with synthetic events. The menu and editor leave Cut, bold and Down Arrow alone when the key reports process code 229. They also leave Paste alone between composition start and end when the event omits `isComposing`. A cancelled italic shortcut leaves history untouched. The previous build cut the note and opened the menu. This checks event handling only. Actual candidate windows, touch handles and the system clipboard remain untested in this replay.

In each `mixed` record, the state arrays give the field text, model text, field start and end, model start and end, and whether Undo is available. The input-method flags report whether key events stayed available to the browser.

## Replacing text without changing it

The [document replay](../../../../site/scripts/test-document-consumer.mjs) applies bold and italic to parts of two matches, saves, replaces a backward selection with an emoji and undoes that change. It then runs Replace All using LF, CRLF and CR endings for a query ending in LF. In the previous package each case reported two changes and altered the document. In the revised build all nine browser cases returned zero, retained both styles and the original selection, stayed clean and preserved the next redo and undo. The [standalone report](../../../web/consumer.json) records the counts as `unchangedReplacements`.

[Writing Desk](../../../../site/scripts/test-studio.mjs) also left Cut, Save and window switching to the input method in detached and inline drafts. [Quill](../../../../site/scripts/test-quill.mjs) left Enter to the input method in Find and distinguished unchanged replacements from missing matches. Both apps passed in all three browsers. The [Quill trace](../../../web/quill.json) shows WebKit selecting UTF-16 range 127–189 for a wrapped line in both appearances. The earlier trace at commit `4518e0049` recorded 147–230. Replaying the previous and updated apps on this Mac gave identical WebKit results. These checks allow each browser to wrap text using its own metrics.

## Read the traces

Each passing entry records four UTF-16 offsets during the focus event. The first pair is the field’s selection and the second pair is the document’s selection. For example, WebKit recorded `[0,0,6,10]` when returning to “Lake” in the revised build. Failed entries include those offsets under `restore` and the actual state at the failed assertion. The original WebKit trace shows zero callbacks for all twelve failed commands even though the selection had already returned by the time the test inspected the field.

## Repeat

From the repository root with site dependencies and Playwright installed, run the following commands. An extracted Web ZIP directory also works as the argument to the test.

```sh
out=$(mktemp -d)
node ports/web/build.mjs "$out/package"
node site/scripts/test-menu-selection.mjs "$out/package" > "$out/results.jsonl"
```

Use `--baseline` after the previous package directory to record known assertion failures without failing the run. Keep it off for the candidate build.

## Touch selection in WKWebView

On December 29, 2026, [iPhone 17](iPhone-17.json) and [iPad A16](iPad-A16.json) simulators on iOS and iPadOS 27.3 ran the same revised Web module in portrait. [XCTest](../../../../reference/search-web/MenuSelectionTests.swift) tapped Select, Edit, Cut, Edit and Undo in each of four fields. The [page](../../../../reference/search-web/MenuSelection.html) records trusted touch targets, the field and model ranges, focus and dismissal. The [verifier](../../../../scripts/check-webkit-menu-selection) checks all three states in each of eight trials.

| Step | Field and model text | Selection start and end | Focus |
| --- | --- | --- | --- |
| Select | North | 1, 4 | Editor |
| Cut | Nh | 1, 1 | Editor |
| Undo | North | 1, 4 | Editor |

All eight trials passed. The Select action sets the range programmatically. The controls use `inputmode="none"` to isolate menu input. This leaves handle dragging, onscreen keyboard layout and dictation untested. To repeat, follow the [simulator prerequisites](../README.md#repeat-on-ios-and-ipados), stop the VMs and run from the repository root.

```sh
python3 scripts/check-webkit-menu-selection --check-recorded
out=$(mktemp -d)
node ports/web/build.mjs "$out/package"
python3 scripts/check-webkit-menu-selection "$out/package" "$out/selection"
```
