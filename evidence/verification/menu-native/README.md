# Menu commands under a held pointer

A mouse press on Notes could invoke Tides if the app replaced the row before release. The [menu](../../../crates/glassloom/src/menu/contact.rs) now checks the original row on each repaint. A disabled or changed row loses the press for the rest of that gesture. Rechecking a held row looks up one slot per panel, even in a long menu. A deliberate drag between unchanged rows still selects the destination.

## Mac replay

On December 28, 2026 the [replay](../../../reference/inspection/menu.rs) passed **26 of 34 scenarios before the fix and all 34 after**. Each run made 2,428 checks across 319 frames. The [paired results](replays.json) include the inputs, action counts, panel counts, first failed checks and inspector build hashes. Both builds used the expanded fixture. The earlier menu source came from `dde064e68`.

| Input | Before | After |
| --- | --- | --- |
| Replace Notes while held, then release | [Tides invoked](mouse-row-replace-late-up-before.png) | [No command invoked](mouse-row-replace-late-up-after.png) |
| Disable Notes during the press, then enable it again | [The panel closed](mouse-row-reenable-replace-before.png) | [The disabled row stays visible](mouse-row-reenable-replace-after.png) and needs a new press |
| Hold Notes with a mouse and tap Map with a finger | [Map invoked](mouse-incidental-tap-finger-up-before.png) | [Notes stays highlighted](mouse-incidental-tap-finger-up-after.png) until the mouse releases |
| Touch the trigger, press Escape, then lift | [The menu opened](touch-trigger-escape-interrupted-before.png) | [The menu stays closed](touch-trigger-escape-interrupted-after.png) |

The four other failures involved an initially disabled row becoming enabled, replacing and restoring Notes, a second contact outside the panel and pressing Home during the trigger preview. Every revised scenario selects Notes exactly once. A fresh press or keyboard selection follows each rejected gesture. The [earlier reveal cases](../../macos/inspection/menu-reveal/README.md) also passed. Escaping the child panel during reveal and reopening it produced two, one and two panels in successive frames. Escape during the root reveal left no panel.

The Apple M2 Max ran macOS 27.3.1 (26C91) with a hidden 360 × 200 pt Metal window at 2× in light appearance. GPUI dispatched mouse and keyboard events and routed synthetic contacts through its touch recognizer. Window activation was simulated. Reduce Motion, Reduce Transparency and Increase Contrast were off.

## Direct contacts in the Mac example

The [AppKit replay](https://github.com/cloakyard/glassloom/actions/runs/52288304051) stopped when the button and its open menu both reported the name Layers. The [test helper](../../../reference/interaction/DirectTouch.m) now distinguishes the two roles and reads the menu's accessible children in order. The app keeps its accessible names.

On December 28, 2026 the eight examples on macOS 27.3.1 (Apple M2 Max) passed 466 frames with 118 callbacks using simulated direct contacts and accessibility actions. The [26 menu frames](../../interaction/touch/macos/menu.json) include 19 open states. In each one the button reported expanded, the menu held focus and the four 44 pt commands appeared in order with Currents disabled. Only Soundings and Depth contours fired, once each. The checker also compares every previously recorded menu field with the [macOS 26 recording](../../interaction/touch/macos/touch.json).

## SwiftUI comparisons

We regraded the following saved runs. The mutation and mixed-input tests above exercise Glassloom independently.

* [Light](../../interaction/menu/light.png) and [dark](../../interaction/menu/dark.png) on macOS 27.2.1, 2×, Keyboard Navigation on. All [30 checkpoints per appearance](../../interaction/menu/results.json) matched the reference panel visibility, trigger focus, highlight bounds and four action receipts. Input included local mouse holds, dragging, releasing outside, clicking a disabled command, Escape, arrow keys, Space and Return. Panel mean absolute RGB error was 10.497 in light and 5.674 in dark out of 255.
* [Three nested menus](../../interaction/menu/finish/macos/results.json) on macOS 26.7.3, 1×, Keyboard Navigation off, Reduce Motion and Reduce Transparency on. Both appearances passed 14 mouse and keyboard stops, including submenu previews, skipping disabled items, invoking Heavy once and cancelling after reopening.
* [External accessibility observation](../row-actions/README.md#nested-focus-during-reveal) of Glassloom on macOS 27.3.1, 2×, Keyboard Navigation off. In both appearances the Weight menu held focus during reveal before Fine became available. Down skipped Medium and selected Heavy. Return invoked Heavy once. The final cancellation preserved that count.

The fixture identifies a command by panel path, index, label, shortcut hint, branch status and row bounds. A new callback behind an identical row is indistinguishable. The earlier [typeahead differences](../../interaction/menu/tree/previews/README.md#text-input) remain. These checks leave physical touch, VoiceOver speech, frame presentation latency and exact visual agreement during reversals unverified.

## Recheck

Run the first two commands on a logged-in Mac. The rest check saved evidence.

```sh
python3 scripts/inspect-macos.py suite native/menu --capture frames --jobs 3 --json
scripts/compare-touch-appkit
scripts/compare-touch-appkit --check-recorded
python3 -m unittest scripts.test_inspect_macos.Inspection.test_menu_command_ownership
python3 scripts/verify-menu.py evidence/interaction/menu --check-recorded
python3 scripts/verify-menu-native-tree.py evidence/interaction/menu/finish/macos --reduced --check-recorded
python3 scripts/verify-row-action-parity.py
```
