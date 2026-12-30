# Capture in the browser

The [press and presentation comparison](motion/README.md) covers the in-page Capture item, its menu and its custom panel. It compares the two presentations with SwiftUI on macOS and the held trigger with SwiftUI menus on iOS and iPadOS. It includes hardware-rendered panel captures, accessible roles, focus and cancellation when a device changes. The Web trigger opens on mouse release. The Mac system status item opens during the press.

## Leaving the application

The Web status control closes the menu or panel when the application loses focus. A second call to `activate()` dismisses the panel. The [public module](../../../ports/web/extra.mjs) and [Lightbox](../../../site/src/lightbox.ts) passed all 24 frame departures in the [new recording](results.json).

### What changed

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

## Focus inside a panel

An embedded field can receive focus while its parent window emits a blur. In the [previous status panel](nested-before.json), clicking or tapping that field closed the panel in all six profiles. The corresponding standalone popover stayed open in all six. This affected a custom panel hosting its own frame. The default Lightbox panel has no embedded field.

The [same-origin replay](nested.json) uses one application frame and one nested caption frame. It types `x` in the caption, checks the panel and accessible expansion state, then switches to the outer document and types `y`. All six revised status panels kept the field and then closed on departure. The six standalone popovers retained the caption too. The status replay also checks cleanup during a synthetic persisted pagehide and a switch back to commands.

Firefox reports the host body during blur and sets the focused frame afterward. For panels containing a frame, [the controller](../../../ports/web/extra.mjs) waits one task before checking focus. It listens in each same-origin child window and renews those listeners after navigation. Panels without a frame still dismiss synchronously. The following [cross-origin replay](#cross-origin-editors-and-nested-help) covers a child that cannot forward its final blur.

## Panel placement and keyboard ownership

The [edge replay](../../../site/scripts/check-status-panels.mjs) tested a 500 × 380 px application frame with mouse and reduced motion and a 390 × 380 px frame with emulated touch and ordinary motion. Each browser opened the panel from all four corners. A separate top-level page exercised the bottom right corner with reduced motion under both input modes.

| Observation | [Before](edges-before.json) | [After](edges.json) |
| --- | --- | --- |
| Touch panels covering the trigger, embedded | 12 of 12 | 0 of 12 |
| Touch panels starting the shared 400 ms reveal | 0 of 12 | 12 of 12 |
| Top-level reduced-motion openings with animation | 0 of 6 | 0 of 6 |
| Panels still open after unhandled Escape in a nested editor | 6 of 6 | 0 of 6 |
| Panels still open after leaving a nested editor, including after navigation | 12 of 12 | 0 of 12 |

A marker for command menus remained on the opener in panel mode. Removing it while the panel owns the opener restores the shared popover placement and touch animation. All 24 embedded openings now leave 13 CSS px between panel and trigger and at least 8 px at the viewport edge. The [SwiftUI panel trace](../status-mac/panel.json) supplied the fixture dimensions of 288 × 162 and the actions Next device and Done. Its measured vertical gap was 6.5 pt. The Web in-page anchor follows Glassloom's popover spacing. The test measures the requested animation duration, with no claim about delivered frames.

In each profile, Tab moved from Next device to Done and back. A caption field two frames deep received text and consumed its first Escape. A second Escape closed the panel and restored Capture focus. Moving to an external input closed the panel without stealing the keystroke, including after replacing the editor document. Repeated activation closed the panel and returning to command mode restored the trigger. Two runs of `glassloom-9d303716b3d15f56` produced identical panel traces. The comparison used `glassloom-23db107b5bb4811d`.

## Cross-origin editors and nested Help

The [browser replay](../../../site/scripts/test-panel-editors.mjs) used two loopback origins. The editor received an `x`, then the user moved to a field outside the app and typed `y` and `z` on either side of dismissal. The editor appeared directly in Capture, inside a same-origin wrapper, or after a local editor navigated to the other origin. A separate Help dialog inside Capture had a same-origin text field that consumed the first Escape.

| Browser observation | [Before](editors-before.json) | [After](editors.json) |
| --- | ---: | ---: |
| Capture left open on departure | 18 of 18 | 0 of 18 |
| Outside field retained both characters | 18 of 18 | 18 of 18 |
| Unhandled Escape closed only Help and restored its launcher | 0 of 6 | 6 of 6 |

In the first test, the app could observe focus entering a foreign editor but received no blur when it left. [The shared popover controller](../../../ports/web/popover.mjs) checks the app’s focus every 100 ms while a status panel delegates focus to an opaque frame. It cannot read that editor’s text or keyboard events. A busy browser can delay that check. The controller also observes focus in accessible parent documents to catch brief departures. All six profiles recorded zero app focus reads in three 250 ms windows, while idle before editing, after returning to a panel control and after teardown. Each window followed a 150 ms settling interval. The same-origin editor instead passes an unhandled Escape to its nearest open dialog. The next Escape closed Capture and restored its trigger on all six profiles.

The comparison used `glassloom-46b566800928947a` and `glassloom-04a158583b9b7b9e`, with only the panel changes applied to the first module. The mouse profile used a 500 px app inside its own origin. The emulated touch profile used a 390 px app inside the other origin. Both used keyboard input and the three browser versions below. This run did not cover Escape from a cross-origin editor, real touch or assistive feedback.

### Escape across documents and after late mounting

When Help lives inside a same-origin frame and contains its own editor frame, Escape must return to the **Help** button inside that frame. A different case adds the first editor to an already open Help dialog. Both cases should keep Capture open. In the [previous run](ownership-before.json), the outer panel closed in four of six framed cases. All six late-mounted editors left Help open.

The controller now checks intermediate documents for an open modal or popover before handling Escape. It also listens for the first frame to load during an opening. In [three identical runs](ownership.json), all 12 cases closed only Help, reported one Escape and returned focus to the correct button. The earlier 18 cross-origin departures and six nested checks retained their recorded results. Only `popover.mjs` differed between `glassloom-6caddd6c92106bc0` and `glassloom-c6b4c8e9c84a6de4`. Tests used the same browser profiles described above, mouse or emulated touch to open Help, programmatic field focus and browser-routed Escape. They do not cover Escape from a foreign document.

### Escape from an embedded editor

In the [24-case replay](escape.json) on `glassloom-fc25c195e95b2a86`, the editor handled the first Escape. The next Escape closed the intended dialog in all 12 same-origin cases. In 12 cross-origin cases that key stayed in the editor. Shift+Tab moved focus back into the host, where Escape worked. All 12 nested Help closures returned focus to Help and left Capture open. All 24 sessions ended at the Capture opener without firing another command.

#### When focus leaves and returns immediately

In the [earlier run](escape-before.json), all six brief exits left Capture open. The test moved focus to a field in a same-origin parent document and back into the panel within one browser task. A 100 ms check could miss the entire trip.

The controller now listens for focus in accessible parent documents while the panel contains an editor. It waits for the focus transfer to finish before dismissing. If a control inside the closing panel regained focus, the launcher receives focus. If focus stayed outside, the panel closes without redirecting it. Closing the panel also invalidates pending callbacks.

| Check on macOS 27.3.1 | Passed |
| --- | ---: |
| Brief departure closed Capture and restored the launcher | 6 of 6 |
| Sustained departure kept both characters in the outside field | 6 of 6 |
| Closing and immediately reopening ignored the previous dismissal | 6 of 6 |

The test covers reachable ancestors. A different-origin parent can hide a brief exit, and an independent cross-origin editor owns its keyboard events. Keep a keyboard path back to the host and an accessible close control.

The [three-origin replay](parent/README.md) measures this gap. If you control all three pages, the [optional frame bridge](bridge/README.md) lets the editor decline Escape and the outer page report a focus departure. In all 12 paired cases the editor kept its first Escape and the next one closed the intended dialog. This requires integration on each page.

The [test](../../../site/scripts/test-panel-escape.mjs) used Playwright keyboard input with a mouse or emulated touch on macOS in the three engines below. Run it with the extracted package.

```sh
node site/scripts/test-panel-escape.mjs "$WEB"/glassloom-* > target/status-escape.json
```

## Test conditions

On December 30, 2026, Playwright ran headless Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 on macOS 27.3.1 (26C91). For the package and Lightbox comparisons, each browser used a 700 px wide light frame with mouse input and reduced motion, then a 390 px wide dark frame with emulated touch and ordinary motion. The nested replay used a 410 × 380 px app frame and a 220 × 72 px child frame with reduced motion. Both tests used keyboard input. The previous ZIP contained `glassloom-67ec106dc39ec3c7`. The nested replay compared `glassloom-c5c70e730525be9a` with `glassloom-a629ee335e17194d`. A synthetic persisted pagehide separately exercised cleanup in the package.

The browser control is in-page. The replay does not establish OS status item placement, a handoff between native windows, spoken feedback, physical touch, browser tab suspension, optical agreement or frame timing. Switching between standalone browser windows needs separate checks.

## Repeat

From the repository root, set `WEB` to the extracted glassloom-web directory. Set `SITE_URL` to a local preview of the corresponding site build for all twelve runs.

```sh
python3 scripts/verify-status-web.py
node evidence/verification/status-web/nested.mjs "$WEB" > target/status-child.json
node site/scripts/test-status-web.mjs "$WEB" target/status-web.json
python3 scripts/verify-status-web.py --site target/status-web.json
```

To check the six package profiles independently, leave the site address unset.

```sh
unset SITE_URL
node site/scripts/test-status-web.mjs "$WEB" target/status-zip.json
python3 scripts/verify-status-web.py --package target/status-zip.json
```

Use the previous ZIP and append `--before` to the Node command to reproduce the earlier failures.

To repeat only the panel edge and editor tests, run the following command. Append `--before` for the earlier `glassloom-23db107b5bb4811d` module.

```sh
node site/scripts/test-status-web.mjs "$WEB" target/status-panels.json --panels-only
```

For the cross-origin and nested Help checks, point the runner at the single module directory. Append `--before` for `glassloom-46b566800928947a`.

```sh
node site/scripts/test-panel-editors.mjs "$WEB"/glassloom-* > target/status-editors.json
```

For the two additional Escape paths, use the following command. Append `--before` with the previous module from `8a5dc3ab6`. The order of listeners can change how often the previous module dismisses Capture.

```sh
node site/scripts/test-panel-editors.mjs "$WEB"/glassloom-* --ownership > target/status-ownership.json
```
