# Share only the item the user reviewed

Opening a share dialog, closing it with `dialog.close()` and immediately opening the next draft used to leave the second preview visible but unusable. The queued close could clear the new item. An activation on a button saved from the first preview could also copy a dismissed draft or approve an item the user had never chosen to share.

The [Web controller](../../../ports/web/share.mjs) now completes dismissal before asking the host for the next item. Each preview gets its own Copy and Choose buttons. Both check the current item, open modal, availability and host cancellation before calling an adapter. A pending request releases its busy indicator when the control is removed. Its eventual completion leaves a replacement control alone.

## Results

The [replay](../../../site/scripts/test-share-handoff.mjs) used the earlier Web preview `glassloom-2e454ccb88680dbd` and the revision `glassloom-1889d6776f3aee89`. Each row counts cases that met every expectation, including the requested data, callbacks, focus, dialog, form and busy state.

| Expected behavior | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Ignore Copy or Choose after a native close | 0/36 | 36/36 |
| Ignore buttons from an older preview when another draft opens | 0/36 | 36/36 |
| Copy only Draft 2 after a native close and immediate reopen | 0/18 | 18/18 |
| Skip the payload provider for a disabled, inert or cancelled launcher | 0/54 | 54/54 |
| Ignore hidden, ARIA-disabled or cancelled Choose actions | 0/54 | 54/54 |
| Keep an untyped launcher from submitting its form on open or during handoff | 0/18 | 18/18 |
| Restore the host’s original busy state after Copy | 0/18 | 18/18 |
| Preserve a replacement request’s busy indicator when the old request finishes | 0/18 | 18/18 |
| Keep the preview closed when Return repeats after Escape | 0/18 | 18/18 |
| Open with Return, tap Choose and restore launcher focus | 18/18 | 18/18 |
| **Total** | **18/288** | **288/288** |

The launcher form recorded 36 submit events before and zero after. The fixture prevented outgoing submissions. Local adapters recorded strings in memory. No system clipboard, external sharing service or recipient was involved. The [existing action checks](../../../site/scripts/test-action-consumer.mjs) also passed [in all three engines](consumer.txt), including a denied copy and a locked launcher during an unresolved request.

## Repeat

Use a button with `type="button"` in a form. Keep the dialog empty before mounting it. Provide the current item from the `item` callback and call `destroy()` when removing the control.

With the [browser dependencies](../../../docs/agent-inspection.md#first-replay) installed and `PACKAGE_DIR` set to an extracted Web package or a Web build directory, run from the repository root.

```sh
node site/scripts/test-share-handoff.mjs "$PACKAGE_DIR"
```

Append `--baseline` to keep observed results from an older build without requiring the new behavior.

The December 29, 2026 run used macOS 27.3.1 (26C91), Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 at 390 × 844 CSS px. Each case ran in ordinary DOM and open and closed shadow roots with standard and reduced motion. The replay uses programmatic button activation for same-task races, browser keyboard events for held Return and emulated touch for Choose. Native SwiftUI timing, system permission prompts, screen reader announcements and physical touch remain unverified.
