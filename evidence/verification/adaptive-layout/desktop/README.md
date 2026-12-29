# Editing across a layout change

On December 29, 2026 the same two Glassloom editors retained their drafts, keyboard order and focus on macOS, Windows and Linux. [All 56 field observations passed](results.json). The two layout helpers used here change position immediately. There is no spring between the row and column.

## What changed

[GlassViewThatFits](../../../../crates/glassloom/src/adaptive.rs) now accepts a known size and a deferred builder. The host tests the size on the requested axes, then constructs just the selected fixed alternative. A fixed frame can appear before or after a measured child. The last choice is always eligible, including when the slot is smaller than every choice.

In the [editing example](../../../../crates/glassloom/examples/adaptive/editors.rs) the parent owns two field entities. A nested geometry reader reports a 348 × 96 pt slot at (46, 108). Typing **a** in Name moves it to (27, 92) and narrows it to 346 pt. The two fields stack, with Name still focused. Tab moves to City. Typing **b** restores the row, with City still focused. Shift-Tab returns to Name. The Windows and Linux runs also switch to Touch after the first focus and back to Desktop after Tab.

| Capture | Input and interface | Field observations | Builder calls per layout pass |
| --- | --- | ---: | ---: |
| [Mac measured](mac/eager.json) | macOS 27.3.1 (26C91), 2×, AX and keyboard | 12 | [14 in 7](mac/eager.log) |
| [Mac declared sizes](mac/lazy.json) | Same input and two entities | 12 | [7 in 7](mac/lazy.log) |
| [Windows](windows/fields.json) | Windows 11 ARM64 26300.10251 in UTM, 96 DPI, UI Automation and keyboard | 16 | [9 in 9](windows/fields.log) |
| [Linux](linux/fields.json) | Debian 13 ARM64, X11 at 1×, Xvfb, llvmpipe, AT-SPI and xdotool | 16 | [11 in 11](linux/fields.log) |

The [SwiftUI comparison](../../../../reference/interaction/AdaptiveEditors.swift) keeps two distinct observations. [AnyLayout](mac/stable.json) keeps the same two editors alive and supplies the focus and value reference. [ViewThatFits with separate copies](mac/branches.json) agreed on the first resize but lost focus. The next Tab selected Name again, so **b** replaced **a**. Preserving the user's edit is intentional. Neither layout helper transfers state between unrelated fields.

The checker requires exactly two enabled text fields with the right names, values, order, focus and rectangles at every step. The Mac client measures from the window, so it removes the 40 × 34 pt panel offset. The guest clients already remove that offset. Mac and Windows expose the inset edit rectangle, one point inside each edge of the 168 × 24 pt field. Linux exposes the full field. The checker requires these exact differences. Builder counts measure construction only. Each fixed alternative still stores a closure and each selected child still needs layout and painting.

## Appearance, movement and input

[The size sweep](../../../../crates/glassloom/examples/adaptive/scene.rs) declares sizes for the first and last alternatives and measures the middle one. Eight steps test exact fits, a one-point reduction, independent horizontal and vertical selection, both axes, overflow and restoration. Moving the nested reader changes local, ancestor and window coordinate markers.

Five new runs covered light and dark on [Mac](mac/light/gpui/roomy.png) and [Linux](linux/light/roomy.png), plus [light on Windows](windows/roomy.png). All 40 frames matched measured SwiftUI geometry with zero edge error and a one-device-pixel rule. Each run delivered 28 expected hits and four intentional misses across 32 pointer probes. Returning to the initial size restored every measured pixel. All 16 Linux frames also matched the previous X11 captures pixel for pixel.

The checker also compares [archived](../../../interaction/adaptive) Windows Server 2022 light and dark captures and Linux X11 and Wayland at 1× and 2× with the new SwiftUI reference. Windows 11 dark mode, fractional scales, animated transforms, safe areas, spoken screen reader output and physical display timing remain outside this run.

## Repeat

From the repository root with Python, NumPy and Pillow, run the recorded comparisons first.

```sh
python3 -m unittest scripts.test_adaptive
python3 scripts/verify-adaptive-editors.py
```

For new captures, use an empty working directory with subdirectories named `mac`, `linux` and `windows`. Each capture tool creates its own output directory. Keep the desktop unlocked and the test window in front.

- **Mac** — Build the `adaptive` example, then run `scripts/capture-adaptive-editors work/mac target/debug/examples/adaptive` with accessibility access. Run `scripts/compare-adaptive` and copy its `light` and `dark` directories into `work/mac`.
- **Linux** — Use the prepared Linux port and window image. Run `scripts/capture-grid-linux --adaptive work/linux /path/to/adaptive`. For each theme, run `GLASS_ADAPTIVE=1 GLASS_APPEARANCE=light GLASS_SCALE=1 scripts/ubuntu-software-vulkan dbus-run-session -- ports/linux/capture x11 work/linux/light /path/to/adaptive`, replacing both occurrences of `light` for the dark capture.
- **Windows** — Build with `scripts/build-windows-arm64 -o adaptive.zip adaptive`. Extract it on a light desktop at 100% scale and run `ports/windows/grid-panel.ps1 -Adaptive -Executable .\adaptive.exe -OutputDirectory work\windows` in PowerShell.

Collect the three directories under one `work` folder. Run `python3 scripts/verify-adaptive-editors.py work --editors-only` to check state and construction, then omit the flag for all image and pointer comparisons.
