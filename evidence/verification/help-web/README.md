# Web HelpLink destinations

**Verified on Web.** All 15 browser navigations opened the requested guide and returned focus to the named link. The [local dialog replay](../help-routing/web.json) also passed all 18 sequences with the same build. Both simulator runs passed all nine touch steps and exposed 44 × 44 pt accessibility frames for both controls. The [SwiftUI comparison](motion/README.md) covers the held button on WebGPU and WebGL 2 and the dialog transition in three browsers. Differences remain in fill, shadow and dismissal. Screen reader speech and physical touch remain open.

## Circular targets in tall form rows

The [previous Linux CI run](https://github.com/cloakyard/glassloom/actions/runs/52659664661) found a 24 × 25 CSS px Help target beside an input. A taller sibling reproduced the stretch at 24 × 62 px on the M2 Max. Centering the Help item in the row now keeps its face and clickable area circular without changing the size of the other controls.

On December 30, 2026, the [tall-row replay](flex-row.json) used `glassloom-9ef6369ef6f7635e` on macOS 27.3.1 with Chromium, Firefox and WebKit. The [test](../../../site/scripts/test-help-web.mjs) places a guide link and local Help button next to a field at least 56 px high. It measures the layout and visible bounds of each target and its inner glass face. All six desktop and emulated touch profiles kept both targets at 24 × 24 or 44 × 44 CSS px, with lens radii of 12 or 22 px. All 15 navigations passed. Input included Return, pointer clicks, modified clicks or middle clicks and emulated taps. Physical mobile input and a fresh Linux CI run remain open.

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

On December 30, 2026, Playwright ran `glassloom-f7635d37512fe8e2` on macOS 27.3.1 (26C91), M2 Max. The [two matching runs](results.json) used separate browser contexts for a light 688 × 484 desktop and a dark 390 × 844 touch viewport with reduced motion. Both Help controls measured 24 × 24 CSS px on desktop and 44 × 44 on touch. The glass layer radii were 12 and 22 px.

| Engine | Desktop inputs | Touch viewport inputs | Surface |
| --- | --- | --- | --- |
| Chromium 161.0.8219.4 | Enter, click, middle click | Enter, tap | SwiftShader WebGPU on desktop and WebGL 2 on touch |
| WebKit 27.2 | Enter, click, Command-click | Enter, tap | Solid |
| Firefox 162.0.1 | Enter, click, middle click | Enter, tap | Solid |

- The browser loaded the app from an intercepted local origin. A separate loopback HTTP server returned the guide. Every visit kept the query and fragment. Every guide tab had a null opener. For the modified click the test removed the blank target first.
- After each tab closed, the driver brought the source tab to the front and checked focus without refocusing the link. Space left navigation alone. Disabled links lost their URL, focus and Tab stop. A mouse press that lost and regained its destination before lift produced no navigation in all six contexts.
- All three engines exposed the expected link name and disabled state in Playwright's ARIA snapshot. The decorative question mark is absent from the accessible content in both states. Chromium's accessibility tree additionally reported the link role, name, disabled state and focus before removal, during removal and after reactivation. The dialog button never submitted its containing form. Destroying both controllers restored the original content and accessible name.
- The [SwiftUI comparison](../help-routing/README.md) uses a 24 pt Mac help button. The previous desktop Web control measured 28 px. These checks do not measure spoken output, physical taps, native Help Book routing or the visual accuracy of a moving glass rim.

The [earlier desktop size check](desktop-size.json) and [earlier dialog run](local.json) used different module revisions. Those paired measurements used one build for all four input environments. The [size check](../../../site/scripts/help-geometry.mjs) requires the exact layout diameter and checks the visible box independently within 0.0001 CSS px. This covers the Linux Firefox [rounding observation](https://github.com/cloakyard/glassloom/actions/runs/52638514927/job/162894161455) of 27.99999237060547 for the previous 28 px target. A visible change of 0.001 px still fails.

## Interrupted presses and nested help

On December 30, 2026 the [Web replay](../../../site/scripts/help-press.mjs) compared [the previous module](interruptions-before.json) with [the updated module](interruptions.json). Playwright ran headless Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 on macOS 27.3.1 (26C91). Each browser used the same two viewport and input profiles as the earlier browser test. Each profile tested both a circular `mountHelpLink` guide and a text anchor mounted with `mountGlassButton`. The pointer sequences used the mouse on both profiles. The narrow profile also exercised a direct emulated tap.

| Gesture | Previously | Updated |
| --- | --- | --- |
| Replace the URL, change and restore it, change and restore the target, or replace the URL on pointer release | 48 stale activations | 0 |
| Replace the URL or replace and restore it during a middle click | 24 stale activations | 0 |
| Replace the URL during a tap | 6 stale activations | 0 |
| Press Enter or call `click()` while the pointer is down | 48 activations in 24 trials | 24 activations in 24 trials |
| Rewrite the same URL, including its equivalent absolute form | 24 activations | 24 activations |
| Hold Enter through a destination change and three repeat keydowns | 12 first destinations | 12 first destinations |
| Press Enter again after key-up | 12 replacement destinations | 12 replacement destinations |

The control checks the destination through release, even if it changes twice in one task. In all 12 held replacement tests, the face now lost its pressed tint before the mouse lifted. Firefox reported a click count of one and an empty pointer type for keyboard activation. The [shared contact guard](../../../ports/web/contact.mjs) uses both fields to preserve that Enter while discarding the previous pointer release. Space retains the browser's native link behavior.

The interruption tests intercepted clicks at the anchor and compared the entire path, query and fragment. The separate navigation check made 15 real requests to a loopback guide, verified the new tab and returned to the original page. The interruption guard covers mounted Glassloom anchors. A plain HTML anchor that only uses `setLinkDestination` retains the browser's native activation behavior.

The [nested dialog replay](nested.json) used the same updated build. Six outer panels each opened the child twice. Held Enter left the newly focused Back button alone. Forward and reverse Tab stayed in the child. Escape dismissed only that child and returned focus to its launcher. On the next opening a click or tap on the launcher followed by held Enter dismissed the child once. Escape then closed the parent and restored the top-level Help button. The three earlier single-panel sequences still passed on all six profiles.

In the [embedded editor replay](../status-web/README.md#cross-origin-editors-and-nested-help), all six profiles returned focus to the Help launcher inside Capture after an unhandled Escape. Previously that key closed Capture first.

The updated tests did not run on the simulators. They do not measure physical touch, assistive speech or the system Help viewer. A scripted `click()` does not establish screen reader behavior.

## Almanac

The [Web showcase](../../../site/src/pages/showcase/almanac.astro) now registers the Help layer on the calendar’s GPU surface. Previously the toolbar background covered the canvas and Help displayed the solid fallback. Calendar help shares the strength and opacity settings. The toolbar’s neutral background is drawn into the backdrop.

On the same Mac, Playwright visited the built showcase at 1100 × 840 in light mode with a mouse and 390 × 844 in dark mode with touch emulation. The button measured 24 × 24 and 44 × 44 CSS px respectively. Chromium and WebKit reported WebGPU and Firefox reported WebGL 2. All six cases showed a live Help layer, opened the dialog, returned focus on Done, switched to the solid face in Opaque mode and restored the live layer when Opaque cleared. The [Almanac route check](../../../site/scripts/test-showcase.mjs) also passed all 18 combinations of those three browsers, light and dark appearance and 1440, 390 and 320 px widths. The narrowest run used 200% root text. These checks identify the API and layer state. They do not establish hardware timing or pixel parity.

## iPhone and iPad help navigation

On December 30, 2026, the [iPhone 17](touch/iPhone-17.json) and [iPad A16](touch/iPad-A16.json) runs used disposable iOS and iPadOS 27.3 simulators in portrait on the same Mac with Xcode 27.3 and the same Web module `glassloom-f7635d37512fe8e2` used for the paired [browser](results.json) and [dialog](../help-routing/web.json) measurements. The [XCTest](../../../reference/search-web/HelpRouteTests.swift) located the named link and button through native accessibility queries. WebKit reported trusted primary touch events on the [packaged WebGL 2 page](../../../reference/search-web/HelpRoute.html) over loopback. Both Help controls had 44 × 44 CSS px targets.

Each run checked nine taps. Navigation used the browser’s normal fragment and scroll handling.

1. Follow Calendar guide to the arrival section more than one screen below the header. Return to the link. Both transitions must change the URL fragment once and move focus to the matching target.
2. Disable the destination, tap the old link center and restore the destination. The disabled tap must leave the scroll position and fragment unchanged.
3. Tap the leading padding 4 px from the left edge of the link and return again. Open Calendar help and tap Done. Focus must move to Done and return to the opener without changing the fragment.

[Native accessibility frames](touch/accessibility.txt) were identical on both devices. Calendar help measured 44 × 44 pt and XCTest reported Other (1). An [isolated HTML comparison](../../../reference/search-web/HelpMarkup.html) on the iPhone showed that adding `aria-haspopup="dialog"` to a plain button changes its XCTest type from Button (9) to Other (1) while keeping its accessible name and full frame. Adding only `aria-expanded="false"` left the type unchanged. Keep the dialog relationship and query by accessible name.

The earlier `glassloom-ff831a8b05f34aab` build exposed a 10 × 22 pt accessibility frame for Calendar guide. A tap near the edge still worked. The plain link produced the same small frame. Hiding just the decorative question mark span from accessibility with `aria-hidden="true"` expanded the plain link’s frame to 44 × 44 pt. Repeating the nine taps with the correction in Glassloom confirmed the full frame on both devices. The link kept its name and Link (42) type. XCTest now checks the exposed width and height independently of the CSS size.

The [grader](../../../scripts/check-webkit-help) checks renderer, geometry, focus, visibility and action counts. Live runs also read both native accessibility frames directly from the XCTest log, independently of the Web page’s CSS measurements. The trace samples settled states after lift. It does not measure display cadence, physical touch or spoken announcements.

## Repeat

Set `WEB` to the extracted `glassloom-web` directory. The test starts a short-lived server on a random IPv4 loopback port. It closes all tabs at the end.

```sh
node site/scripts/test-help-web.mjs "$WEB" target/help-guide.json
node site/scripts/test-help-routing.mjs "$WEB" target/help-dialog.json
python3 scripts/verify-help-routing.py --web target/help-dialog.json
node site/scripts/test-button-ownership.mjs "$WEB"/glassloom-* > target/help-buttons.json
```

Use the earlier `glassloom-9d303716b3d15f56` module and append `--before` to the `test-help-web.mjs` command to reproduce the stale activations. The updated module was `glassloom-b470fae4aa66bc37`.

Grade the archived touch traces and run the negative tests with Python. The last two commands repeat the touch runs and the isolated markup comparison using Xcode 27.3, XcodeGen and the iOS 27.3 runtime. Stop both VMs first. Use a new output directory. The runner removes each disposable simulator before starting the next one.

```sh
python3 scripts/check-webkit-help --check-recorded
python3 scripts/test_webkit_help.py
python3 scripts/check-webkit-help "$WEB" target/help-route
python3 scripts/check-webkit-help-markup target/help-markup
```
