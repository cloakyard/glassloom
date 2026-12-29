# Standalone ControlGroup commands

An icon toolbar gives each command a square within a glass capsule. Applying the same placement to standalone labels squeezed Save, Edit and Send into [three 36 pt squares](before/inline-wide.png) with [9 pt gaps](before/inline.json). SwiftUI puts these commands on one contiguous 24 pt row. The [desktop group](../../../crates/glassloom/src/toolbar/adaptive.rs) now offers `inline_labels()`. Each command uses the existing GlassButton input, accessibility and focus paths. The toolbar and its overflow menu can keep the same action definitions. Toolbar glass strength and overflow options apply only when the group is used as a toolbar item.

```rust
let actions = GlassControlGroup::new("actions")
    .action(GlassToolbarAction::new("save", "Save", save_icon, save))
    .action(GlassToolbarAction::new("edit", "Edit", edit_icon, edit).disabled(read_only))
    .action(GlassToolbarAction::new("send", "Send", send_icon, send));

div().flex().child(actions.inline_labels())
```

A flex parent lets the group fit its labels. The [example](../../../crates/glassloom/examples/adaptive_toolbar/overflow.rs) aligns the group at the leading edge of a constrained pane in each direction. A narrower pane [wraps whole commands](mac/light/ltr/inline-narrow.png). The [touch profile](mac/dark/rtl/inline-touch-wide.png) gives each command a 44 pt minimum target. The [Web comparison](../group-box/README.md) covers `data-gl-inline` on Web.

## Measurements

The [SwiftUI reference](../../../reference/interaction/ControlGroupReference.swift) ran in hidden AppKit windows on December 29, 2026, with macOS 27.3.1 (26C91), Xcode 27.3, Apple M2 Max and a 2× display. Standard motion, transparency and contrast. Separate [left-to-right](mac/ltr.json) and [right-to-left](mac/rtl.json) processes used temporary launch arguments. Each measured light and dark appearances at 372 pt, 214 pt and 372 pt again, then enabled Edit. The 16 snapshots record actual callbacks from accessible buttons. Save, Edit and Send measured 53.5, 47.5 and 55 pt across. [Metal](mac/light/ltr/inline.json) measured 54, 48 and 55 pt across.

| Run | Input | Frames | Largest horizontal edge or size difference | Largest label offset from center | Largest face sample difference out of 255 |
| --- | --- | ---: | ---: | ---: | ---: |
| [macOS Metal](mac/results.json), 2×, light and dark | Injected pointer, key, AXPress, direct contact | 260 | 1 pt | 0.5 pt | 0 |
| [Windows 11 ARM, build 26300.10251](windows/results.json), 96 dpi | UI Automation, SendKeys, pointer | 48 | 6 pt | 1 pt | 0 |
| [Ubuntu 26.10 ARM](ubuntu/results.json), Xvfb, 1× | AT-SPI, xdotool keyboard and pointer | 48 | 3 pt | 1 pt | 0 |

The [grader](../../../scripts/verify-control-group-guests.py) reads button order, roles, bounds, enabled states, focus, command history, focus ring pixels and label ink at each step. On the Mac it checks both the 24 pt desktop and 44 pt touch profiles. The touch profile uses the same label widths as desktop. The narrow 92 pt wrap and touch height are Glassloom requirements outside the native comparison. Guest measurements compare logical units at 1× against SwiftUI at 2×. The guest runs cover the light desktop profile and allow for system font differences. Both reading directions use English labels. The Mac allows 2 pt of horizontal error. The guests allow 6 pt per command width and 16 pt at a row edge. All runs require the correct height, order, shared edges and at most 2 pt of label offset. The face sample must stay within two channel levels of SwiftUI.

- Save and Send activate on release. Disabled Edit stays unchanged on press and receives no keyboard stop. Tab and Shift-Tab traverse enabled commands. Once enabled, Edit responds to Space and an accessibility action. The snapshots check every callback in order, including releases that must produce no action.
- Three widths and a return to the starting width exercise reflow. The [restored image](mac/light/ltr/inline-restored.png) must exactly equal the earlier focused frame. The same rule applies after releases and ignored presses.
- On Windows, UI Automation exposes each command under a Group. Invoking Edit places focus on Edit. AXPress and AT-SPI invocation retain the keyboard stop on Send. On both guests the final outside click clears button focus.
- The [Mac replay](../../../reference/interaction/ToolbarReplay.rs) also grabs Save, crosses to Send and releases without invoking either. Moving out and [back inside](mac/dark/rtl/inline-back-inside.png) restores feedback and invokes Save once. It checks rejected AXPress on disabled Edit and distinguishes contact cancellation from a successful tap.
- The [earlier active SwiftUI study](../group-box/README.md) supplies direct pointer samples during a 280 ms hold. At four points below each command’s top, idle and held values were 227 and 189 in light appearance, 48 and 83 in dark. The table counts face samples separately from the dividing lines.

**Visible difference.** The divider between commands remains darker in light appearance (156 against 173) and brighter in dark appearance (113 against 100). SwiftUI hides the adjacent line during a press. The [Glassloom press](mac/light/ltr/inline-save.png) keeps that line. The reports retain these samples separately, six points down the separators. Exact divider fidelity remains open.

Physical touch, assistive speech, continuous timing, high contrast, long localized labels, enlarged desktop type and custom palettes remain unverified for the standalone desktop row. These tests cover the named controls and interactions. They do not establish pixel parity, guest hardware GPU performance or a match to a mobile recording.

## Reproduce

Run the archived checks from the repository root with Python, NumPy and Pillow.

```sh
python3 scripts/verify-control-group-guests.py --mac evidence/verification/control-group/mac
python3 scripts/verify-control-group-guests.py --captures evidence/verification/control-group/windows
python3 scripts/verify-control-group-guests.py --captures evidence/verification/control-group/ubuntu
python3 -m unittest scripts.test_control_group
```

On a 2× Mac with SwiftUI, Xcode and the Rust workspace ready, choose a new output directory. The second command rechecks the existing icon toolbar and overflow placements.

```sh
python3 scripts/verify-control-group-guests.py --capture-mac target/control-group-mac
python3 scripts/verify-desktop-toolbar.py --capture target/toolbar-mac
python3 scripts/verify-control-group-guests.py --plan target/control-group.json
```

Copy the plan to each guest and use the matching `adaptive_toolbar` example binary. In the Ubuntu checkout run the following command with an unused output directory.

```sh
scripts/capture-search-linux --toolbar target/control-group.json target/group-ubuntu path/to/adaptive_toolbar
```

Run the Windows capture from PowerShell on the 96 dpi test desktop. The driver takes foreground input while the example runs.

```powershell
.\ports\windows\search-panel.ps1 -Executable .\adaptive_toolbar.exe -Plan .\target\control-group.json -OutputDirectory .\target\group-windows
```

Grade each returned directory with `--captures`. Guest checks compare against the committed Mac reference.
