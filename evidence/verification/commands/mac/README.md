# Field Notes desktop commands on macOS

[76 checked states](results.json) · [Light](light/states.json) · [Dark](dark/states.json) · [SwiftUI reference](../../../interaction/notebook/swiftui/frames.json)

The public [notebook](../../../../crates/glassloom/examples/notebook/scene.rs) ran in two hidden windows per appearance on macOS 27.3.1 (26C91), Xcode 27.3, Apple M2 Max, 2× Metal, Reduce Transparency off. The SwiftUI menu data is from the existing macOS 26.7.3 (25G342) reference. Only command semantics and shortcut mappings are compared across those OS versions.

| Control | What the run checks |
| --- | --- |
| CommandMenu | Pin Note changes to Unpin Note and back. Archive Copy availability follows the active window. Native actions, key equivalents and accessibility presses update only the targeted note. The disabled row refuses activation. |
| CommandGroup | Mark Draft and Save Snapshot appear in order with a divider. The replacement takes Command-P and Print is absent. Invoking each changes the corresponding notebook state. |
| SidebarCommands | Hide Sidebar changes to Show Sidebar and back. Hiding from the shelf moves focus to the editor. The in-window menu, Control-Command-S and native commands update view content and captions. Switching windows restores local captions without changing installed action tags. |

Each step checks the active and inactive model, AppKit menu validation, 12 shortcut mappings, 14 stable tags and the preview and sidebar pixels. Open menus also check the native accessibility items, enabled state, order, bounds and keyboard highlight against the rendered image. The two windows finish with two and one archive entries respectively. Identical images are stored once within each theme.

## Reproduce

With Python 3, NumPy and Pillow, check the archived runs from the repository root.

```sh
python3 scripts/verify-desktop-commands.py | diff -u evidence/verification/commands/mac/results.json -
```

On a Mac with the prepared Rust workspace, Xcode and a 2× display, record and verify into a new directory.

```sh
python3 scripts/verify-desktop-commands.py --capture target/desktop-command-check
python3 scripts/verify-desktop-commands.py --captures target/desktop-command-check
```

The [recorder](../../../../reference/interaction/CommandReplay.rs) sends GPUI pointer and key events, calls AppKit menu validation and dispatch, and presses mounted accessibility peers. The [test bridge](../../../../reference/interaction/CommandPeers.m) supplies the main window identity in the isolated recorder process because hidden windows cannot become main. GPUI receives a corresponding activation event. The shelf is focused directly before the sidebar cases. The notebook uses its ordinary state-aware captions throughout. Only the older [archived notebook traces](../../../interaction/notebook/) retain the historical fixed captions.

These checks exclude physical input, VoiceOver speech, menu bar compositing, transition timing and pixel equivalence to SwiftUI. The SwiftUI document menu has extra system actions. Its sample uses counters where Field Notes marks a draft or saves a snapshot. Inspector and Toolbar have generic Toggle labels in Field Notes and only their shortcut mappings are compared here.
