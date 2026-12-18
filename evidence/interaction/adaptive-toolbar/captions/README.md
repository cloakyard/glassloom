# Long titles and translated overflow commands

Run `python3 scripts/verify-toolbar-captions.py` from the repository root with Pillow and NumPy installed. It remeasures the images, matches names against the command labels reported by AppKit, checks the focus and action traces, and compares the measurements with [results.json](results.json). Title spans are horizontal ink bounds in points. A selection gives the left edge, right edge and vertical center of the accent fill. Right edges are exclusive.

## What SwiftUI did

The [native study](../../../../reference/interaction/AdaptiveToolbarTitles.swift) sets seven window titles, including an empty string and Japanese text. It repeats the study with English and German command captions. These are explicit strings, with no change to the operating system locale. For each of 434 observations the recorder approaches the requested width from 900 pt. It reads visible commands from the active window's NSToolbar and checks the actual window width. The samples on both sides of each transition are in the [English](swiftui/en/titles.json) and [German](swiftui/de/titles.json) traces. A separate [resize study](../resize/README.md) covers the return direction.

All 14 runs admitted Previous and Next at 388 pt, Pin, Copy and Share at 529 pt, and Add at 537 pt. In the [840 pt capture](swiftui/de/4-840.png) the long German title spans x=109–404. Its ink spans x=109–242 at [540](swiftui/de/4-540.png), [400](swiftui/de/4-400.png) and [360 pt](swiftui/de/4-360.png). The measurement uses the title line between the system controls and the nearest command. The advance in the trace is a separate 13 pt font estimate. It does not determine the title width.

## What changed in Glassloom

In the [original Linux window](before/share.png), the child panel covered most of the parent. Its selected row ran from x=84 to 351. The parent now reserves room for its widest immediate submenu, up to half the available pair width. A child can open on either side and fits the larger free side when both are constrained. Only panel padding overlaps. Compare the [parent](linux/x11/1/tools.png) with [Share](linux/x11/1/share.png) at 1×.

The [first Mac](before/mac.png), [Windows](before/windows.png) and [Linux](before/linux.png) title captures used the same inset but let the title grow after the last inline group disappeared. They reached x=298–304. The revised trailing layout leaves the extra space before More. The text runs are shaped with the ellipsis included. The full caption remains in the accessibility tree.

## Replay

The [17 steps](../../../../ports/toolbar_captions.steps) use a 360 × 280 pt client. A 96 pt inset represents space for window controls inside the 232 pt leading slot. On a Mac the test window has a separate system titlebar, which the grader excludes. The first action enters the tools submenu, skips disabled Copy, selects Share and switches to English and back. The replay returns to the parent and re-enters before invoking Share. It then invokes Next and cancels a third menu. The only expected receipts are Share and Next, in that order.

The Mac probe dispatches keystrokes and reads the concrete AppKit accessibility elements. Windows sends keys to the foreground example and reads UI Automation. Linux uses xdotool or wtype and an external AT-SPI client. The focus owner, enabled state, full menu item names, title bounds and active row position are checked at each settled step. A branch can preview its children before Right moves focus into them. The Linux driver also retains the first observations at startup and on opening. They are outside the settled-frame comparison. The archived application logs contain just the action receipts.

- [Native, Mac and Windows recordings](https://github.com/cloakyard/glassloom/actions/runs/49175012546) at `b816f471`. Host metadata is in [swiftui](swiftui/host.txt), [mac](mac/host.txt) and [windows](windows/environment.json).
- Linux ran the same source on software Vulkan. Run `scripts/compare-adaptive-toolbar-linux --captions` on a prepared desktop with the X11 and Wayland fixture dependencies. X11 covers 1×, 1.25×, 1.5× and 2×. Wayland covers light and dark appearances at 1× and 2×.
- [Earlier title recordings](https://github.com/cloakyard/glassloom/actions/runs/49174263495) at `7d492951`. The original overlapping menu used the Linux example with translated commands before the panel change in `efb3001b`.

This comparison covers single-line titles and two levels of overflow in this layout. Native menu geometry, right-to-left text, speech output, input latency and the first visible frame remain separate questions.
