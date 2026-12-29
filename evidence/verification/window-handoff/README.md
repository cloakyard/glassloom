# Keep modeless alerts tied to the active scene

Closing a modeless alert calls application code before its result is delivered. A callback could activate an old Erase button during that interval, turning Cancel into approval. If the application opened an editor during cleanup, the older scene could also pull focus back to the launcher. The next character went missing.

The [window group](../../../ports/web/windows.mjs) now checks the scene’s abort signal before accepting a button action. The action must still belong to the alert and be visible and enabled. Buttons inside a form no longer submit it. A held Return cannot approve a newly opened prompt. Closing restores the requested focus target unless a callback has raised another scene or moved focus.

## Browser results

The [replay](../../../site/scripts/test-window-handoff.mjs) compared Web modules `glassloom-44341177cfcad398` and `glassloom-bd75b24f1af5aa2a`. Each count includes ordinary DOM and open and closed shadow roots in three engines. A passing case requires the expected result, open windows, focus, typed characters and form submission count.

| Expected behavior | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Keep Cancel after a stale Erase click during teardown | 0/9 | 9/9 |
| Send the next character to the new editor or the field selected during cleanup | 0/18 | 18/18 |
| Reject a disabled, hidden, cancelled or moved Erase action | 0/36 | 36/36 |
| Ignore a repeated Return on the safe prompt | 0/9 | 9/9 |
| Honor Return on the safe prompt, block it on the destructive prompt, allow focused Return and touch, and cancel with Escape | 45/45 | 45/45 |
| Show and hide tools without submitting the form and skip disabled or cancelled launches | 0/27 | 27/27 |
| **Total** | **45/144** | **144/144** |

The earlier build recorded 45 unintended destructive approvals, nine repeated safe approvals and 45 form submission events. Each count fell to zero. The fixture used in-memory callbacks and prevented outgoing submissions.

The [Writing Desk replay](../../../site/scripts/test-studio.mjs) also passed [37 steps](studio.jsonl) per browser with separate windows and with popups blocked. It checked title editing, selection, undo, redo, external close, a safe default and explicit destructive confirmation. That separate site run used the opaque rendering path and included touch emulation in the inline layout.

## Reproduce

Install the [browser dependencies](../../../docs/agent-inspection.md#first-replay). Set `PACKAGE_DIR` to an extracted Web package or build directory and run from the repository root.

```sh
node site/scripts/test-window-handoff.mjs "$PACKAGE_DIR"
```

Append `--baseline` to record failures from an earlier build. The December 29, 2026 run used macOS 27.3.1, Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. Inputs included browser keyboard events, emulated touch, programmatic activation during callbacks and a synthetic repeated Return. Physical touch, platform window management, screen reader announcements and native SwiftUI timing remain unverified.
