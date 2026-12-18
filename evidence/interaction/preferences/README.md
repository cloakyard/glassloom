# Grouped settings

The [shared sequence](../../../ports/preferences.steps) drives the [Preferences example](../../../crates/glassloom/examples/preferences/scene.rs) through 61 states. Run it on X11 and Wayland at 1× and 2× with `scripts/compare-studio-linux --preferences` in the Linux test environment. The [Mac and Windows recording](https://github.com/cloakyard/glassloom/actions/runs/49491292279) used revision `f694dbff`. The [SwiftUI reference](../../../reference/interaction/GroupedFormReference.swift) captures the layout separately on the same Mac.

| Backend | Scale | Observations |
| --- | --- | --- |
| [Mac](mac/results.json) | 1× | Active Aqua window on macOS 26.7.3, Reduce Transparency and Reduce Motion enabled |
| [Windows](windows/results.json) | 96 DPI | Windows Server 2022, keyboard and pointer input |
| [Linux](linux/results.json) | 1× and 2× | X11 and Wayland with software Vulkan, keyboard, pointer and AT-SPI snapshots |

Run `python3 scripts/verify-grouped-form.py` from the repository root. To grade a fresh desktop artifact, pass `--desktop DIR`. On Linux pass `--linux DIR` containing both backends and both scales. The verifier reads full screenshots, measures the three pairs of marker rectangles, checks switch and picker changes, footer updates and the slider after a material change, and matches the Linux focus and control values to each step. It excludes the 32 pt Mac title bar. The recorded operating system and window identifiers describe these sessions only.

At 500 pt, all six marker rectangles match SwiftUI in both directions. At 274 pt, SwiftUI shows 118 pt of a 186 pt fixed label. Glassloom wraps its value to the next line, preserving the full label and adding 24 pt to the section. The real switch label wraps next to the switch. See [grouped settings](../../../docs/research.md#grouped-settings) for the control-size differences.

A 500 × 192 pt viewport exposes two marker rows at a time at either end. The second label starts at y = 165 pt and ends at 78 pt in both SwiftUI and Glassloom. The verifier recovers each scroll offset from that label, then checks every other rectangle against the clipped wide layout. The wheel moved 60 pt on Mac and 48 pt on Windows and Linux on the first step. All six recordings reached the same 87 pt limit and returned to zero.

In the interactive pane, Page Down moves the switch off screen while it keeps focus. Page Up restores the first section. With the slider focused, Page Up changes its value instead. The verifier checks the visible slider track after narrowing the pane, enlarging the text, reducing the height to 108 pt and mirroring the form. It also checks that the material stays inside the pane and that clicking the scrolled switch twice restores it.

The Linux recordings were refreshed with revision `3c289638` to check focus on each radio button and exact stepped slider values. The controls keep their edits through a round trip to the marker view. Tab and Shift-Tab moved and restored visible focus on Windows and Linux. The Mac frames did not change during that pair of steps. See the [separate accessibility replay](../preferences-focus/README.md) for Mac traversal with Keyboard Navigation enabled, assistive edits and Orca output. These captures do not verify Mac traversal, screen-reader speech, physical GPU timing, dark mode or arbitrary text lengths.
