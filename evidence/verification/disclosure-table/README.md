# Keeping a nested table usable after a deletion

The [table example](../../../crates/glassloom/examples/table/scene.rs) keeps selection by row ID. Closing a folder now puts the keyboard cursor on the nearest visible ancestor. Reopening it reveals the same selected children. When an app deletes the selected row, it can use `reconcile_after_removal` to move to the next sibling in the old display order, fall back to the previous sibling, or return to the parent.

## What the replay checks

The [SwiftUI test](../../../reference/catalog/CatalogTests.swift) selects Shore, selects Pine, closes the folder, checks that Shore disappears and opens the folder again. The [grader](../../../scripts/verify-disclosure-table.py) checks those four XCTest results and matches the expanded captures by SHA-256 for [iPhone 17](../atlas-adaptive/native/iPhone-light-table.png) and [iPad A16](../atlas-adaptive/native/iPad-dark-table.png) in both appearances. These iOS and iPadOS 27.3 simulator runs used XCTest touch and typing on build 24C64.

The additional nested selection, sorting and deletion cases test the Glassloom API. They do not establish a native deletion policy. In the example, select Shore, Shift-Down to extend through Pine, then Delete. Both children disappear. Live remains selected as a leaf and its disclosure control disappears. A second path removes a collapsed Coastal subtree. Selection moves to Tide. In ascending title order, deleting Shore falls back to Pine, which now comes before it.

[All four runs](results.json) passed 46 steps each. The checks cover 1,248 visible rows and 160 painted selections. Every capture samples all nine row slots for leftover highlights, including after the last record disappears. The three levels of disclosure expose four depths of rows.

| Host and input on December 29, 2026 | Observed behavior |
| --- | --- |
| [macOS 27.3.1](mac/host.txt), M2 Max, Metal, 2× light and dark, injected GPUI keys and pointer events in a hidden window | A [closed folder](mac/light/collapse.png) has no visible selected children. AppKit reports the folder as focused. The replay checks the outline, sort labels, cell contents and disclosure levels. |
| [Windows 11 ARM](windows/host.json), UTM, 96 DPI, light, SendKeys and pointer | UI Automation focuses the grid and reports selected tree items. Row centers and the 13 pt indentation steps match the [expanded table](windows/table/pine.png). |
| [Ubuntu 26.10 ARM](linux/host.json), UTM, X11, Xvfb, software Vulkan, light, xdotool | AT-SPI follows the active row through collapsed ancestors, then returns focus to the empty grid. The [recovery state](linux/table/near.png) reports Tide as selected and focused. |

Both guests expose named Expand and Collapse buttons. The replay verifies each name and target, including the removal of obsolete buttons. Neither guest exposed a separate expansion value on the row in this capture. Spoken feedback, guest dark appearance, physical touch and continuous motion remain unverified here.

## Reproduce

Run the [regression tests](../../../scripts/test_disclosure_table.py) and compare the archived frames with the expected states. Use Python with Pillow installed.

```sh
python3 -m unittest scripts.test_disclosure_table
python3 scripts/verify-disclosure-table.py | diff -u evidence/verification/disclosure-table/results.json -
```

For fresh captures, use a clean output directory. The Mac capture needs the prepared GPUI checkout. On the guests use the table executable built for the target platform.

```sh
python3 scripts/verify-disclosure-table.py --mac target/disclosure-mac
python3 scripts/verify-disclosure-table.py --plan target/disclosure.json
scripts/capture-search-linux --table target/disclosure.json target/disclosure-linux /path/to/table
```

```powershell
.\ports\windows\search-panel.ps1 -Executable .\table.exe -Plan .\target\disclosure.json -OutputDirectory .\target\disclosure-windows
```
