# Capture when focus moves to another document

**Partial.** The Web status control now closes the menu or panel when the application loses focus. A second call to `activate()` dismisses the panel. The [public module](../../../ports/web/extra.mjs) and [Lightbox](../../../site/src/lightbox.ts) passed all 24 frame departures in the [new recording](results.json).

## What changed

The [previous package](before.json) kept both presentations open on all six browser profiles. After moving away, a second activation of the panel also left it open. Closing a native dialog during a window blur can itself return focus to the opener. In Firefox that took the keyboard away from the new document. The fix makes the opener inert for that synchronous close only. Normal Escape and selection still restore focus to Capture.

The [runner](../../../site/scripts/test-status-web.mjs) embeds the app in a frame. The test highlights Scan Document, clicks the outer document's input and types one character. It then switches to panel mode, moves from Next device to Done with Tab, clicks the outer input and types a second character. Both window blur events must be browser-generated. The outer field must retain both characters. No import may occur before the final intentional selection.

| Observation | Before | After |
| --- | --- | --- |
| Package menu left open after leaving | 6 of 6 | 0 of 6 |
| Package panel left open after leaving | 6 of 6 | 0 of 6 |
| Package panel still open after another activation | 6 of 6 | 0 of 6 |
| Lightbox surfaces left open after leaving | Unmeasured | 0 of 12 |
| Keyboard selection after both returns | Unmeasured | One import in each of 12 runs |

The [SwiftUI status recording](../status-mac/README.md) supplies the command order, enabled states, Down selection, panel actions, dismissal on another status press and panel dismissal on switching apps. The [Mac Lightbox trace](../status-mac/glassloom.json) also covers menu deactivation and explicit focus on Done. All browser runs exposed only Scan Document as enabled. In the touch profiles, the selected command and both panel buttons measured 44 CSS px high. The earlier Lightbox panel buttons measured 42 px in the Chromium touch profile.

## Test conditions

On December 30, 2026, Playwright ran headless Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 on macOS 27.3.1 (26C91). Each browser used a 700 px wide light frame with mouse input and reduced motion, then a 390 px wide dark frame with emulated touch and ordinary motion. Both used keyboard input. The previous ZIP contained `glassloom-67ec106dc39ec3c7`. The new module was `glassloom-c5c70e730525be9a`. A synthetic persisted pagehide separately exercised cleanup in the package.

The browser control is in-page. The replay does not establish OS status item placement, a handoff between native windows, spoken feedback, physical touch, browser tab suspension, optical agreement or frame timing. Standalone browser windows and embedded applications containing their own child frames need separate checks.

## Repeat

From the repository root, set `WEB` to the extracted glassloom-web directory. Set `SITE_URL` to a local preview of the corresponding site build for all twelve runs.

```sh
python3 scripts/verify-status-web.py
node site/scripts/test-status-web.mjs "$WEB" target/status-web.json
```

To check the six package profiles independently, leave the site address unset.

```sh
unset SITE_URL
node site/scripts/test-status-web.mjs "$WEB" target/status-zip.json
python3 scripts/verify-status-web.py --package target/status-zip.json
```

Use the previous ZIP and append `--before` to the Node command to reproduce the earlier failures.
