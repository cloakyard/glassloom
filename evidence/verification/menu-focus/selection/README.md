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
