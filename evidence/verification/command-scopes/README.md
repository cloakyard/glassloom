# Web commands in nested editors

Pressing a shortcut inside an editor used to send it to the surrounding application. A disabled inner action could therefore run the outer action. On December 29, 2026, the [same replay](../../../site/scripts/test-command-scopes.mjs) reproduced this with a regular document and both open and closed shadow trees.

| Action across nine profiles | [Before](before.json) | [After](after.json) |
| --- | ---: | ---: |
| Valid shortcut sent to the intended editor | 0 | 9 |
| Shortcut sent to the parent when the inner action was inactive, in a disabled region or unavailable | 27 | 0 |
| Direct invocation allowed in an inactive menu or a disabled region | 18 | 0 |
| Action fired after focus restoration deactivated its menu or removed its opener | 18 | 0 |
| Unrelated shortcuts sent to the outer application | 9 | 9 |
| Dynamic label reads per command on opening | 2 | 1 |

The [command controller](../../../ports/web/commands.mjs) checks the closest matching binding before dispatch. A disabled binding leaves the key to the browser. A sibling outside the editor and a field left behind after destroying the inner controller both reached the parent. During focus restoration, the controller checks that the opener is still mounted and enabled and that the menu and command remain available. The visible title and accessible name share a single read. A separate [callback count](dispatch.jsonl) found one context read, one validation and one action per successful direct invocation and closed-menu shortcut in each engine, with 1,000 repetitions per path.

## Compare with SwiftUI

The [Field Notes reference](../../interaction/notebook/swiftui/frames.json) recorded programmatic menu actions in an active macOS 26.7.3 window at 800 × 460 pt, 1× with reduced transparency. We used seven states from that run. The Web fixture uses the public controller and application callbacks. It checks the shared commands within the application. Operating system menu items and physical keyboard interception remain separate.

- **CommandMenu.** All 12 key equivalents and modifiers matched. Pin Note became Unpin Note and Archive Copy became available after pinning. Clicking the launcher with the mouse and typing A followed by Enter archived one more copy. Alternating between two browser pages by keyboard changed the sidebar in the addressed page alone.
- **CommandGroup.** Mark Draft followed the host's New group. Save Snapshot replaced Print. The original group IDs remained unchanged. The two commands appeared in the SwiftUI order with one separator. The count after Pin, Archive, Mark Draft and Save Snapshot was 0, 1, 11 and 111. Focus returned to the editor each time.
- **SidebarCommands.** The sidebar group came before the inspector group. With a row focused, tapping View and then Hide Sidebar moved focus to the editor before hiding the row. The label became Show Sidebar. Control–Command–S restored the sidebar with editor focus. The fixture supplies state-dependent label getters and the focus destination. The standalone Field Notes demo retains the desktop Toggle labels.
- **Accessibility.** Chromium's accessibility tree exposed the displayed titles, disabled states and keyboard equivalents for all seven inspected rows in each of the three profiles. At 200% text size the long German and Arabic sidebar labels wrapped within the button. The first row remained visible, at least 44 CSS px high and free of horizontal overflow. Escape returned focus to the editor.

The browser host was an Apple M2 Max on macOS 27.3.1 (26C91). Playwright used Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 headlessly. Each engine used a light 800 × 460 CSS px page at 1× and two 390 × 844 CSS px pages at 2×. The open shadow case used Light and the closed case used Dark, right-to-left layout and reduced motion. Inputs included browser keyboard, mouse, emulated taps and direct controller calls. The tests inspect application behavior and geometry. They do not establish system focus after switching applications, spoken announcements, physical touch or an optical match to the desktop menu bar.

## Touch and return

The [Light](light.txt) and [Dark](dark.txt) replays used the [iOS and iPadOS 27.3 references](../../interaction/convergence/menu/README.md) at 402 × 874 and 820 × 1180 CSS px. Each engine exercised motion and reduced motion. Across 108 reversals the largest trigger opacity change at handoff was below 0.0003. All 96 early releases kept the trigger width continuous. The [interruption run](interruptions.txt) passed all 360 cases. These are animation timeline checks and scripted inputs. They do not measure display cadence.

## Repeat

Run from the repository root with the site dependencies and Playwright engines installed. The emitted modules and source produced identical scope reports. The saved motion reports identify the module build used for those replays.

```sh
out=$(mktemp -d)
mkdir "$out/base"
git archive f22fcb12c ports/web | tar -x -C "$out/base"
node ports/web/build.mjs "$out/built"
node site/scripts/test-command-scopes.mjs "$out/base/ports/web" --before > "$out/before.json"
node site/scripts/test-command-scopes.mjs > "$out/after.json"
node site/scripts/test-command-scopes.mjs "$out/built" > "$out/build.json"
cmp "$out/after.json" "$out/build.json"
node site/scripts/measure-command-dispatch.mjs "$out/base/ports/web" ports/web
node site/scripts/test-menu-handoff.mjs "$out/built"
node site/scripts/test-menu-handoff.mjs "$out/built" --dark
node site/scripts/test-menu-interruptions.mjs "$out/built"
```
