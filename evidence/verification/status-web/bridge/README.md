# Dismiss a panel across cooperating frames

When a status panel embeds a caption editor from another origin, the editor receives Escape. The Glassloom app can also [miss a brief focus transfer](../parent/README.md) from that editor to a third origin hosting the app.

The optional [panel-frames.mjs](panel-frames.mjs) example lets the host report that focus left the app and lets the editor request dismissal after declining Escape. It uses browser message ports and the existing Glassloom 0.3 package. Each side must explicitly participate. Copy this file into the three projects and serve it locally on each origin.

## Connect the three pages

Choose the exact HTTP or HTTPS origins from your deployment configuration. Include nondefault ports and omit paths and trailing slashes. Use one adapter for one status panel with a fixed editor frame, either directly in the panel or inside its Help dialog.

1. On the **outer page**, identify the specific iframe containing the app.

```js
import {observeHostFocus} from "./panel-frames.mjs";

const detach = observeHostFocus(
  document.querySelector("#app-frame"), "https://app.example.com"
);
```

2. In the **caption editor**, handle your own shortcuts first. Only offer a key when the editor is ready to dismiss. This example assumes `closeSuggestions()` returns true if it dismissed a list.

```js
import {editorDismissal} from "./panel-frames.mjs";

const caption = document.querySelector("#caption");
const intent = editorDismissal("https://app.example.com", active => {
  caption.inert = !active;
});
function onKey(event) {
  if (event.key !== "Escape" || event.defaultPrevented || event.isComposing) return;
  if (closeSuggestions()) event.preventDefault();
  else intent.offer(event);
}
window.addEventListener("keydown", onKey);
```

The callback is optional. Use it for a caption that belongs exclusively to this panel. If the field also has its own availability rules, combine them with the presentation state. Destroying the receiver ends an active presentation.

3. Inside the **app**, keep the handle from `mountMenuExtra` and the dialog you passed to it. Install the adapter before the first opening. The host and caption listeners should already be ready. An editor load while the panel is open renews the connection.

```js
import {bindPanelFrames} from "./panel-frames.mjs";

extra.setPanel(true);
const disconnect = bindPanelFrames({
  extra, dialog,
  editor: dialog.querySelector("#caption-frame"),
  hostOrigin: "https://host.example.com",
  editorOrigin: "https://caption.example.com"
});
```

Call `disconnect()` before replacing the editor or destroying the app controls, `detach()` when removing the app frame and `window.removeEventListener("keydown", onKey)` followed by `intent.destroy()` when disposing of the editor.

The app creates fresh ports on opening. Receivers check the sender's origin and its specific window. The host sends only an outside-focus notice. The editor sends only an Escape request. It keeps modified, repeated and composing keys, native search clearing and local modal or popover actions. The app rechecks focus and dialog ownership before calling the nearest dialog's native `requestClose()`. The implementation sends no caption text, key event, selector or control identifier. No frame receives access to a neighbor's document.

Keep visible dismissal controls and keyboard navigation. The first key can arrive before an invitation, and browsers without `requestClose()` use the standard keyboard route. The integration cannot change the behavior of a nonparticipating page, an opaque sandbox or a frame deeper than the configured editor.

## Recorded comparison

The [replay](../../../../site/scripts/test-panel-frames.mjs) used the unmodified `glassloom-bb3c45027b4ebce3` package on macOS 27.3.1 (26C91), December 30, 2026. Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 each ran four combinations. Mouse input used a light 500 px app with Reduce Motion enabled. Emulated touch used a dark 390 px app with ordinary motion. Each profile tested a direct caption and a caption inside Help, with browser keyboard input. All pages were served locally on three loopback origins.

| Check | Without integration | With integration |
| --- | ---: | ---: |
| Editor kept its first Escape | 12/12 | 12/12 |
| Next Escape dismissed the intended dialog | 0/12 | 12/12 |
| Panel closed after a brief departure | 0/12 | 12/12 |

In the [recording](results.json), six Escape requests closed Capture and returned focus to its launcher. Six closed only Help and returned focus to its button. A further Escape closed Capture. The wrong application origin, another frame on the expected origin and ports kept from an earlier opening all failed to dismiss the active dialog.

The driver focused the outer field, requested a 20 ms pause, then tried to return to the caption. The time in the receipt comes from the outer field's focus and blur events. A null interval means the field kept focus and the return did not complete. The count can change with scheduling. All 12 sustained exits with the adapter closed the dialogs, kept both typed characters in the outer field and fired no command.

### Protect the inactive caption

In the [WebKit comparison without the callback](webkit-before.json), the driver could focus a caption in a hidden frame after dismissal. A subsequent `q` edited the hidden caption in all four cases. Letting the editor make its own caption inert removed those edits. None of the 12 enabled runs delivered the key to a hidden field. The callback is asynchronous, so the editor should still reject edits after its own session ends.

These checks cover desktop browsers. Hardware touch, assistive feedback and independent third-party editors remain open.

## Run again

Use the repository's Playwright dependencies and set `WEB` to the extracted `glassloom-web` folder.

```sh
node site/scripts/test-panel-frames.mjs "$WEB"/glassloom-* > target/panel-frames.json
python3 scripts/verify-status-web.py --bridge target/panel-frames.json
```

With no arguments the verifier checks both saved recordings. Pass `--package target/status-zip.json` alongside `--bridge` to check that the [status replay](../README.md#repeat) used the same package and browser versions. The verifier requires the bridge to close Capture without hidden edits in every run. It allows the ordinary focus check to catch a slow trip in a fresh run.

To inspect the original WebKit behavior separately, run the following command. A future browser may prevent the hidden edits on its own.

```sh
node site/scripts/test-panel-frames.mjs "$WEB"/glassloom-* --unguarded-webkit > target/unguarded-webkit.json
```
