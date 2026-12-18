# Standard materials

The [native chart](../../../reference/interaction/MaterialReference.swift) and [Glassloom chart](../../../crates/glassloom/examples/material/scene.rs) put five 608 × 80 pt surfaces over one 640 × 480 pt backdrop. Each row samples the same navy, cream, green, coral and eight-point stripes. Rows run from Ultra thin to Ultra thick. The two small rectangles measure primary and secondary ink without antialiased text edges.

| Recorder | Conditions | Files |
| --- | --- | --- |
| [SwiftUI](https://github.com/cloakyard/glassloom/actions/runs/49454646869) | macOS 26.7.3, 1×, Aqua and Dark Aqua, Reduce Transparency enabled | [Settings](swiftui/conditions.json) · [Light](swiftui/light-normal.png) · [Dark](swiftui/dark-normal.png) |
| [Glassloom on Mac](https://github.com/cloakyard/glassloom/actions/runs/49456253738) | 1×, Aqua window, Reduce Transparency enabled, light and dark material overrides | [Settings](mac/conditions.json) · [Measurements](mac/results.json) |
| [Glassloom on Windows](https://github.com/cloakyard/glassloom/actions/runs/49456253738) | Windows Server 2022, 96 DPI, D3D11 | [Host](windows/host.json) · [Measurements](windows/results.json) |
| Glassloom on Linux | Mesa software Vulkan, X11 and Wayland at 1× and 2× | [Measurements](linux/results.json) · [X11](linux/x11/2/light-normal.png) · [Wayland](linux/wayland/2/dark-normal.png) |

## What matched

All 30 solid samples agreed with SwiftUI on all six runs. The table lists the neutral sRGB channel for the background, primary ink and secondary ink, in that order. Each value represents three equal channels.

| Thickness | Light | Dark |
| --- | --- | --- |
| Ultra thin | 222 / 67 / 95 | 32 / 232 / 156 |
| Thin | 228 / 69 / 101 | 38 / 233 / 162 |
| Regular | 234 / 71 / 107 | 44 / 233 / 168 |
| Thick | 240 / 72 / 113 | 50 / 234 / 174 |
| Ultra thick | 246 / 74 / 119 | 56 / 235 / 180 |

The [38-state sequence](../../../ports/material.steps) changes one parameter at a time. A grayscale light profile leaves dark materials in color. Switching back restores grayscale. Reset, returning the backdrop and turning off explicit opacity each recover the original frame exactly. On Mac the system setting keeps the surface solid throughout.

## Blur and tint

The first Linux kernel sampled the same phase of a repeating pattern after the requested blur exceeded the last mip level. A 2× light run had peak-to-peak stripe contrasts of 15, 0, 16, 31 and 31. Half-step sampling with separable 1, 3, 3, 1 weights reduced the last three readings to 12, 5 and 0. Compare the [unfiltered](linux/x11/2/light-sharp.png) and [filtered](linux/x11/2/light-normal.png) rows. The checker requires stripe contrast to decrease within one level of rounding. It independently measures how much the solid color bands change when the background swaps.

Run `python3 scripts/verify-material.py` to regrade the archive. Use `scripts/compare-studio-linux --material` for a new desktop replay. Each result contains the strongest stripe contrast in each row and the largest channel difference from the SwiftUI solid swatches. The translucent runs also report the mean absolute RGB change at the green patch and the response to a 24-level change in tint brightness.

The SwiftUI host could only supply a reduced-transparency baseline. Translucent values are provisional. Live SwiftUI vibrancy, system appearance transitions, increased contrast, different display profiles and physical GPU timing remain open. The swatch comparison excludes glyph rasterization and corner coverage.
