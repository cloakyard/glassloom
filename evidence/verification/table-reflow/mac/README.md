# Table selection after a drop on macOS

A quick drop at the bottom edge left about 9 pt of the last selected row clipped. The table now waits for the host to apply the move, then reveals the selected block on the first redraw if it fits. The pointer path uses the same target as the keyboard and the position editor. Returning the unchanged data snapshot rejects the move and restores the scroll position from before the drag.

The [results](results.json) report the smallest visible height of any selected row immediately after releasing at (100, 326) pt. Each row is 24 pt high. Compare the [clipped pair](before/light/pair-drop.png) with the [same drop after the fix](light/pair-drop.png).

| Selection | Before, light | Before, dark | After, both |
| --- | ---: | ---: | ---: |
| Cascade | 15.012 pt | 15.017 pt | 24 pt |
| Cascade then Shift-Down | 15.008 pt | 15.011 pt | 24 pt |
| Dawn then Shift-Up | 15.011 pt | 15.030 pt | 24 pt |

## Coverage

On December 29, 2026 the [hidden replay](../../../../reference/interaction/TableReplay.rs) ran on an Apple M2 Max with [macOS 27.3.1 and Xcode 27.3](host.txt). It used the public table example's data, the [production control](../../../../crates/glassloom/src/table.rs), a 560 × 328 pt window at 2× and standard contrast and transparency. The table begins 64 pt below the top. The replay simulated activation inside GPUI, dispatched mouse and keyboard events and read back Metal frames without presenting a window.

Each of the 164 states has a PNG and an [AppKit inspection](../../../../reference/interaction/TablePeers.m) of the actual AXOutline. The checks compare selected rows, row focus, disclosure depth, expansion, visible cell values in column order, sort labels and column widths against the host. Each appearance includes the following states.

| States | Comparison |
| ---: | --- |
| 24 | [Core sequence](light/core.json) against [SwiftUI](../../../interaction/table/mac/light/swiftui/states.json). Selection, ordering, disclosure, sort reversal, resize, clipping and keyboard scroll. Painted row markers, active selection and dividers are checked independently of the model. |
| 21 | First 21 [column steps](../../../../ports/table_columns.steps). Preview, cancellation, release outside the header, reorder, F6 and arrow focus, sorting and resize. The [SwiftUI outline](../../../interaction/table/columns.json) uses AppKit moveColumn to move Title last. Widths followed their columns in both cases. The reference starts at 233, 144 and 100 pt and the example at 242, 172 and 109 pt. |
| 8 | Initial selection, six [SwiftUI group states](../../../interaction/table/groups.json) and stationary drag at the bottom edge. The pair moved by drag, Alt-Up, Alt-Down, a host move-to-top command and a final drag to append. The host command skipped the menu. |
| 29 | Quick drops in both selection directions, immediate and delayed veto, Escape, selection change and a replacement snapshot with identical row IDs. The replay checked the 2 pt insertion line before interruption. A late release left the replacement and changed selection intact. A veto after scrolling restored the original visible rows. |

The [earlier SwiftUI captures](../../../interaction/table/mac/host.txt) used macOS 26.7.3 at 1×. The comparison uses point geometry and state. The [2× window study](../../outline-menu/README.md) covers menus and edits with a reserved scrollbar gutter. Overlay scrollbar widths, a native column drag, physical input, VoiceOver speech, display timing and pixel fidelity across scales remain unverified here. The drop fix still needs replay on the other desktop platforms.

## Replay

From the repository root with Python, NumPy and Pillow, run the [verifier](../../../../scripts/verify-desktop-table.py) against the archive. The second command captures new frames in an unused directory on a 2× Mac with Rust and Xcode.

```sh
python3 scripts/verify-desktop-table.py
python3 scripts/verify-desktop-table.py --capture target/table-replay-new
```
