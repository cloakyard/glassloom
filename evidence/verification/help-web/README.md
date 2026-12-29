# Web HelpLink destinations

**Partial.** All 15 browser navigations opened the requested guide and returned focus to the named link. The [local dialog replay](local.json) also passed all 18 sequences with the same build. Screen reader speech and SwiftUI appearance and motion comparisons remain open.

## Choose a destination

Use a real anchor for a guide and a button for local instructions. Keep the URL, target and rel on the anchor so the browser owns navigation. Use a descriptive name that makes sense when read without the surrounding toolbar.

```html
<a id="guide" href="/guide/calendar#arrival" target="_blank" rel="noopener">Guide</a>
<button id="local" type="button">Help</button>
<dialog id="panel"><p>Choose an arrival date.</p><button>Done</button></dialog>
```

```js
// Import mountHelpLink and setLinkDestination from the Web module's index.mjs.
// Include layout.css from the matching module directory.
const anchor = document.querySelector("#guide");
const instructions = document.querySelector("#panel");
const guide = mountHelpLink({opener: anchor, label: "Calendar guide"});
const local = mountHelpLink({
  opener: document.querySelector("#local"), label: "Calendar help",
  dialog: instructions, done: instructions.querySelector("button")
});

// While switching terms, remove the active destination and its Tab stop.
setLinkDestination(anchor, null);
setLinkDestination(anchor, "/guide/calendar?term=winter#arrival");
```

For a live surface, supply each controller with an `invalidate` callback that schedules the surface update. Pass `[guide.layer, local.layer]` as its layers. The [fixture](../../../site/scripts/test-help-web.mjs) shows the complete connection. Destroy the surface and both controllers when removing the view.

## Browser and input coverage

On December 30, 2026, Playwright ran `glassloom-c5c70e730525be9a` on macOS 27.3.1 (26C91), M2 Max. The [two matching runs](results.json) used separate browser contexts for a light 688 × 484 desktop and a dark 390 × 844 touch viewport with reduced motion. Both Help controls measured 28 × 28 CSS px on desktop and 44 × 44 on touch. The glass layer radii were 14 and 22 px.

| Engine | Desktop inputs | Touch viewport inputs | Surface |
| --- | --- | --- | --- |
| Chromium 161.0.8219.4 | Enter, click, middle click | Enter, tap | SwiftShader WebGPU on desktop and WebGL 2 on touch |
| WebKit 27.2 | Enter, click, Command-click | Enter, tap | Solid |
| Firefox 162.0.1 | Enter, click, middle click | Enter, tap | Solid |

- The browser loaded the app from an intercepted local origin. A separate loopback HTTP server returned the guide. Every visit kept the query and fragment. Every guide tab had a null opener. For the modified click the test removed the blank target first.
- After each tab closed, the driver brought the source tab to the front and checked focus without refocusing the link. Space left navigation alone. Disabled links lost their URL, focus and Tab stop. A mouse press that lost and regained its destination before lift produced no navigation in all six contexts.
- All three engines exposed the expected link name and disabled state in Playwright's ARIA snapshot. Chromium's accessibility tree additionally reported the link role, name, disabled state and focus before removal, during removal and after reactivation. The dialog button never submitted its containing form. Destroying both controllers restored the original content and accessible name.
- The [SwiftUI comparison](../help-routing/README.md) uses a 24 pt Mac help button. Keep the size difference visible. These checks do not measure spoken output, physical taps, native Help Book routing or the visual accuracy of a moving glass rim.

## Repeat

Set `WEB` to the extracted `glassloom-web` directory. The test starts a short-lived server on a random IPv4 loopback port. It closes all tabs at the end.

```sh
node site/scripts/test-help-web.mjs "$WEB" target/help-guide.json
node site/scripts/test-help-routing.mjs "$WEB" target/help-dialog.json
python3 scripts/verify-help-routing.py --web target/help-dialog.json
node site/scripts/test-button-ownership.mjs "$WEB"/glassloom-* > target/help-buttons.json
```
