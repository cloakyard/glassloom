# Opaque menu colors

A uniform host color lets Glassloom approximate the color of SwiftUI’s opaque menu without sampling any pixels behind the panel. The menu stays solid with Reduce Transparency. When a host omits the hint, the panel uses the neutral measurements.

[Light workbench](workbench/light-default.png) · [Dark workbench](workbench/dark-default.png) · [Integration guide](../../../../docs/integration.md#add-a-glass-menu)

## Six additional backgrounds

Mean absolute error in 8-bit RGB, averaged equally across slate, ivory, plum, gold, blue and teal. None of those six colors determined the model coefficients. The earlier keyboard fixture already used teal.

| Appearance | Region | Before | After |
| --- | --- | ---: | ---: |
| Light | Flat face | 7.222 | 0.333 |
| Light | Outer two pixels | 6.815 | 3.950 |
| Light | Full rounded panel | 12.266 | 5.496 |
| Dark | Flat face | 31.278 | 0.222 |
| Dark | Outer two pixels | 25.523 | 2.593 |
| Dark | Full rounded panel | 33.529 | 5.301 |

[Original measurements](macos/before/tones/results.json) · [Updated measurements](macos/after/tones/results.json)

The [first run](https://github.com/cloakyard/glassloom/actions/runs/49008346633/attempts/1) caught one stale closed-window capture in dark mode when switching from plum to gold. The archive uses the [clean repeat](https://github.com/cloakyard/glassloom/actions/runs/49008346633/attempts/2) at `e4bfa34c` and the [updated renderer](https://github.com/cloakyard/glassloom/actions/runs/49009070789) at `d9ef062a`. All open SwiftUI panel pixels were identical across those runs. The [new recording check](https://github.com/cloakyard/glassloom/actions/runs/49009404592) waits for the bare host before opening the menu and records retries. It never selects a frame based on how closely the menu matches.

Both runs used macOS 26.7.3, Xcode 26.6, arm64, a key window, 1× scale, Reduce Transparency and Reduce Motion on, Increase Contrast and Keyboard Navigation off. Each application recorded 34 stops per appearance. The grader verifies the initial background, 16 closed and open pairs, and dismissal. It checks the action count, focus, selection, backdrop, first command, flat interior and final return to the original black sample. The repeat has no weight in the score.

Six neutral fields from black to white produced a face of 242 in light mode and 20 in dark mode, with rim values of 252 and 41. The red, green and blue fields determined the response to color. For each encoded sRGB channel from 0 to 1, subtract the weighted mean using 0.2126 red, 0.7152 green and 0.0722 blue. Add that difference times 44 or 69 to the neutral face, and times 52 or 136 to the rim, for light and dark respectively. The implementation bounds outputs, keeps the rim at least as bright as the face, and rounds to 8 bits. Tint controls the chroma contribution. Rim strength interpolates from the face to the edge color. The two settings default to 1.

The [grader](../../../../scripts/verify-menu-tones.py) uses the same 157 × 165 panel at (93, 105) and 13 pt radius for every image. The face sample avoids the text, divider and chevrons. The full mask includes those elements and the two-pixel rim. The trigger and exterior shadow lie outside the mask. SwiftUI shows a second bright pixel in light mode. Glassloom uses one 1 pt border. Text rasterization and rounded corners still differ.

## Input and accessibility

The separate [before](macos/before/results.json) and [after](macos/after/results.json) keyboard runs matched all 14 SwiftUI stops in each appearance. The mean changed-pixel error for the eleven open checkpoints went from 11.957 to 5.636 in light mode and 33.106 to 5.319 in dark mode. This measurement includes child panels and highlighted rows.

Linux used the real example with `--submenus --opaque` on software Vulkan, at both 1× and 2× on X11 and Wayland. Each of eight [light](linux/light) and [dark](linux/dark) windows passed 22 steps for keyboard previews, focus, disabled commands, dragging, dismissal and AT-SPI activation. The expected command sequence was None, Heavy, Fine, Heavy. No glass worker or pipeline entry appeared between those events or elsewhere in the window log. The grader checks actual face colors at each depth, active accents and inactive parent highlights.

In the [workbench](../../../../crates/glassloom/examples/calibration/menus.rs) press **U** and open **Layers** on the right. Close the panel and use **T** to cycle the backgrounds. Reopen the panel after changing the controls. The [test profile](workbench/profile.txt) sets both values to zero. Reloading it and then pressing **B** restored the default panel exactly while the reference stayed fixed. The [saved frame test](../../../../scripts/test_menu_tones.py) checks both readouts against rendered pixels on Linux X11 at 1×.

These runs leave live transparency, refraction, the trigger, shadow matching, spoken feedback and physical GPU performance open. The Linux scale checks cover interaction and solid colors. A 2× Mac is still needed to grade native edge thickness.

## Reproduction

On a Mac matching the host settings above, run `./scripts/compare-menu --tones` and `./scripts/compare-menu --tree --reduced`. Keep the fixture in front and grant the recording permissions described in the [guide](../../../../docs/integration.md#add-a-glass-menu). On Linux run `GLASS_APPEARANCE=light ./scripts/compare-linux --menu --tree --opaque` and repeat with `dark`.

To regrade the archive from the repository root, use the following commands.

```sh
root=evidence/interaction/menu/tones
python3 scripts/verify-menu-tones.py "$root/macos/before/tones" --baseline --check-recorded
python3 scripts/verify-menu-tones.py "$root/macos/after/tones" --check-recorded
for run in before after; do
    python3 scripts/verify-menu-native-tree.py "$root/macos/$run" --reduced --check-recorded
done
for theme in light dark; do
    python3 scripts/verify-menu-tree.py "$root/linux/$theme" "$theme" --opaque --check-recorded
done
python3 -m unittest scripts.test_menu_tones
```
