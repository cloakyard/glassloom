# Keep Web editors, tools and Settings connected

Opening Desk Tools used to take focus from the editor. Opening a second draft replaced the text **and** the mounted face of every visibility button. Closing Settings after its launcher disappeared could strand keyboard input. The [packaged Web replay](../../../site/scripts/test-window-scenes.mjs) exercises the [window group](../../../ports/web/windows.mjs), glass buttons, slider, Library and [Settings controller](../../../ports/web/library-settings.mjs) together.

## What changed

The starting module was `glassloom-0c462cb79ad71ac8`. The final replay loaded `glassloom-e46deeb8134aaced` from the extracted preview `Glassloom-Web-dev-2b163ab47e67.zip`. The same archive passed [144 window handoffs](handoff.jsonl) across ordinary and shadow DOM and [six Settings focus runs](settings.json) covering 24 open and return cycles. All three reports matched the previous preview after accounting for the module name.

| Check | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Minimize an inline editor and use the menu to restore its draft, focus and selection | 0/18 | 18/18 |
| Open a floating utility above the editor and hide it on a simulated owner blur | 0/18 | 18/18 |
| Keep both mounted glass button faces and the tools icon | 0/18 | 18/18 |
| DOM mutations in three unrelated visibility controls per 100 open and close cycles | 1,200 | 0 |
| Open Settings from a second link and return focus to it | 0/18 | 18/18 |
| Recover focus at the list after removing the active Settings link | 0/18 | 18/18 |
| Block disabled, hidden, vetoed and repeated Settings requests | 0/18 | 18/18 |
| Keep a safe alert open on Return during composition | 0/18 | 18/18 |
| Cancel, reopen, reject unfocused destructive Return and confirm explicitly | 18/18 | 18/18 |

Each run observed only the toolbar subtree during the 100 cycles. The counter covers attribute and child-list mutations and excludes work inside scene contents. It measures avoided DOM writes. Frame delivery, memory use and wall-clock speed need separate measurements.

## Comparisons and limits

* **Window and UtilityWindow.** The [SwiftUI window recordings](../../interaction/apple-27/catalog/windows/README.md) used macOS 27.3.1 (26C91), Xcode 27.3, 2×, both appearances, scene actions, title-bar clicks and an Accessibility slider increment. Each Web run follows all 13 settled states. It compares focus, reuse, minimization, restoration, closure and the shared strength change from 50 to 100. The fixture supplies the same 360 × 190 content size. SwiftUI can reuse a number after close. A Web remount gets a fresh identity. The Web panel uses a manual popover, checked by hit testing. Synthetic owner blur and focus exercise hiding and resumption. A second pass uses the actual keyboard and touch bindings to set and reopen the slider at zero.
* **WindowVisibilityToggle.** The original desktop SwiftUI buttons and menu commands were disabled throughout. On Web both bindings follow scene visibility, including Show while minimized. The [subsequent paired replay](../window-visibility/README.md) compares enabled SwiftUI commands inserted after first presentation with both Web bindings.
* **SettingsLink.** The [SwiftUI Settings recordings](../../interaction/apple-27/settings/README.md) used pointer, keyboard and Accessibility on the same Mac. The Web replay opens one dialog from two links, checks Enter, Space and touch activation, retains the edited profile and returns to the requester. Opening from search preserves Lagoon, Lake and Larch through dismissal and the next keystroke. Refocusing and filtering leaves Lake. The Web list receives focus where SwiftUI recorded a window. The two links share one Library in this test. Cross-window synchronization and spoken focus are outside this comparison.
* **AlertScene.** The SwiftUI [iPhone](../../interaction/apple-27/catalog/0.3/sequence/iPhone.json) and [iPad](../../interaction/apple-27/catalog/0.3/sequence/iPad.json) simulator sequences on iOS and iPadOS 27.3 (24C64) exercised cancel, reopen and confirm. The Web alerts are modeless. The test checks the accessible role, name, message relationship and both button names, then confirms by tap and by Return on the focused destructive button. The mobile reference establishes the decision sequence only. Native alert modality, timing and screen reader announcements remain unverified.

Six additional desktop runs used actual browser popups. Repeated activation preserved the typed draft in the same window. External close reset its launcher and a later open created a fresh editor. Both close paths aborted the mount before disposal. A separate alert window reported Cancel, Clear and external close as false, true and false. Browser-managed minimization of detached windows and switching applications on the host remain unverified.

The built [Writing Desk](../../../site/src/studio.ts) also passed [37 steps per browser and window mode](studio.jsonl) with the [site replay](../../../site/scripts/test-studio.mjs). This separate check used the opaque path at 1160 × 920 with popups and at 375 × 920 with popups blocked. It exercised draft selection, undo and redo, reopening, the tools slider, external close and explicit destructive confirmation. All three touch runs reopened the saved title Cedar after discarding a later edit.

## Reproduce

The December 30, 2026 run used macOS 27.3.1, Playwright Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 in light and dark appearances. Viewports were 402 × 874 at 3×, 820 × 1180 at 2× and 1180 × 900 at 2×. Inputs included browser keyboard and pointer events, emulated taps, scripted actions, a synthetic slider input, owner focus events and composition events. These runs cover control behavior. They do not measure physical touch, trackpads, GPU optics or animation fidelity.

Install the [browser dependencies](../../../docs/agent-inspection.md#first-replay). Set `PACKAGE_DIR` to the extracted `glassloom-web` folder and run from the repository root.

```sh
node site/scripts/test-window-scenes.mjs "$PACKAGE_DIR"
node site/scripts/test-window-handoff.mjs "$PACKAGE_DIR"
node site/scripts/test-settings-parity.mjs "$PACKAGE_DIR"/glassloom-*
```

Append `--baseline` to the first command for the previous module. That mode records missing features and skips the extra popup and utility keyboard exercises. No network service, user documents or saved settings are required.
