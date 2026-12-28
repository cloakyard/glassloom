# Conditional Group on Linux

[The visible Group example](../../../../crates/glassloom/examples/group_probe.rs) matched SwiftUI’s child order, roles, checked values and left edges in all eight Linux runs. A client observed 384 individual checkboxes over 152 settled states. All 76 X11 and Wayland frame pairs at the same scale and appearance agreed pixel for pixel.

## Conditions

On 28 December 2026 we used Debian 13 ARM64 in Docker with Mesa 25.0.7 llvmpipe, normal contrast and standard motion. Both X11 (Xvfb, Openbox and xdotool) and Wayland (Sway and wtype) ran in light and dark at 1× and 2×. The 360 × 200 logical pixel window received keyboard input. The [AT-SPI reader](../../../../ports/linux/group_probe.py) walked the entire tree in client order after each key, including the application and frame.

The [SwiftUI reference](../swiftui.jsonl) ran on macOS 27.3.1 (26C91) at 2× in a hidden window with accessibility presses. It supplies ten snapshots. The other nine Linux observations repeat the preceding tree during traversal. The [Mac GPUI replay](../mac.jsonl) supplies the expected keyboard focus sequence. SwiftUI did not have system focus in the hidden window.

## Findings

- Space checked First, Second and Outside exactly once each. Removing Second, removing both grouped children, restoring them and exchanging the order of the padding and frame modifiers preserved all three checked values. Every visible checkbox exposed the click action.
- Relative to the row’s 32 px inset, the left edges measured 4, 40 and 72 px initially, 4 and 36 px after removing Second, 0 px for Outside alone, and 4, 48 and 88 px after reversing modifiers. Reinsertion put Second before Outside. No extra group or focus stop appeared.
- Tab and Shift-Tab traversed visible children only and wrapped in both directions. The checker requires visible checkmarks, matching 16 px boxes and a 3 px focus ring on the active control. It also rejects paint outside the measured bounds. The [light strip](light/x11-1.png) and [dark strip](dark/wayland-2.png) show all 19 frames in the order of the adjacent JSON records.

These measurements cover settled states, including placement and keyboard traversal. [The form study](../README.md#visible-layout-and-pointer-input) covers pointer input. Speech, removing the currently focused child, physical keyboard input, hardware rendering and frame timing remain unverified here. The hidden SwiftUI comparison does not establish checkbox color or focus-ring parity.

## Reproduce

The first three commands recheck the recorded frames, accessibility trees and negative controls with NumPy and Pillow. The last command uses Docker to capture a fresh comparison and writes the packed images and [measurements](results.json) into the scratch directory’s `replay` folder.

```sh
python3 scripts/verify-group-parity.py
python3 scripts/verify-group-linux.py
python3 -m unittest scripts.test_group_linux
scripts/compare-linux --group-probe "$(mktemp -d)"
```
