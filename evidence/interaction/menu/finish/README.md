# Menu triggers and edges

[Light workbench](workbench/light-default.png) · [Dark workbench](workbench/dark-default.png) · [Edited profile](workbench/profile.txt) · [Integration guide](../../../../docs/integration.md#add-a-glass-menu)

The [paired Mac run](https://github.com/cloakyard/glassloom/actions/runs/49053166888) captured SwiftUI and Glassloom at 1× on [macOS 26.7.3](macos/host.txt) with Metal. Reduce Motion and Reduce Transparency were on. Increase Contrast and Keyboard Navigation were off. The SwiftUI pixels matched the [previous comparison](../tones/macos/after/tones) across both sweeps. The [nested keyboard replay](macos/results.json) also passed all 14 stops per appearance.

## Six validation colors

The [grader](../../../../scripts/verify-menu-tones.py) scores the same six validation backgrounds before and after this change. The model uses the other nine backgrounds, six grays and three primaries. The final return to black checks for residual color. Each number is mean absolute error in 8-bit RGB, with equal weight for slate, ivory, plum, gold, blue and teal. Lower is closer to SwiftUI.

| Region | Light before | Light now | Dark before | Dark now |
| --- | ---: | ---: | ---: | ---: |
| Closed trigger fill | 106.000 | 0.500 | 73.444 | 0.167 |
| Open trigger fill | 117.833 | 0.500 | 80.056 | 0.278 |
| Closed trigger including glyphs | 101.104 | 10.386 | 71.501 | 12.019 |
| Open trigger including glyphs | 111.338 | 11.707 | 77.224 | 13.526 |
| Straight inner edge | 3.944 | 0.167 | 0.111 | 0.111 |
| Corners | 6.995 | 5.729 | 6.954 | 6.008 |
| Outer two pixels | 3.950 | 1.792 | 2.593 | 2.234 |
| Flat panel face | 0.333 | 0.333 | 0.222 | 0.222 |
| Rounded panel | 5.496 | 5.393 | 5.301 | 5.284 |

The [full report](macos/tones/results.json) separates the 5 × 5 px trigger sample from the 88 × 24 px control. Across all 15 backgrounds in each appearance and both states, the largest mean fill error was one level. The fill blends the supplied solid host toward black in light mode or white in dark mode, by 19/255 at rest and 42/255 while open. The enabled label and arrow share a contrast check against that fill. They can differ deliberately from SwiftUI, especially over [very light](macos/tones/dark/swiftui/open-05-ffffff.png) or [very dark](macos/tones/light/swiftui/open-00-000000.png) backgrounds. See the [light](macos/tones/light/gpui/open-00-000000.png) and [dark](macos/tones/dark/gpui/open-05-ffffff.png) results. The renderer targets at least 4.5∶1 for the composited ink before antialiasing. The screenshot checks count visible label and arrow pixels separately.

The panel has a continuous outer curve and a 13 pt radius. Its second light edge lifts the face by four levels before clipping. The straight edge sample excludes the corners. Each corner measurement includes the pixels outside the nominal arc and up to three pixels inside it, within a 21 px square. This counts excess coverage even where the rounded panel mask excludes it. Desktop shadows, native 2× geometry, live refraction over textures and spoken feedback remain open.

## Linux replay

X11 and Wayland at 1× and 2× each ran in both appearances with software Vulkan. Each [solid window](linux) passed 22 interaction and AT-SPI stops without a glass worker or pipeline. The [translucent replay](translucent) recorded the same accessibility states and the same 112 frame hashes as the [existing atlas](../tree/previews/linux). The tests read that atlas directly, so the unchanged pixels are stored once.

In the X11 workbench at 1×, press **U** for Menus and leave Teal selected. Open Layers and press Escape once to focus the trigger. Capture both states at defaults, reload the [edited profile](workbench/profile.txt) with **L**, then use **B** to compare defaults. Close the menu before using each shortcut. Repeat in dark mode after resetting. The [tests](../../../../scripts/test_menu_finish.py) check both pairs of swatches, the fixed reference crop, the change in corner coverage and the complete restored sample in each state. The open trigger can be up to two levels darker than its swatch under the Linux shadow.

## Repeat the checks

Run `./scripts/compare-menu --tones` and `./scripts/compare-menu --tree --reduced` on a Mac with the same settings. On Linux use `./scripts/compare-linux --menu --tree --opaque` and then omit `--opaque` for live panels. Set `GLASS_APPEARANCE` to `light` and `dark` in turn.

To regrade the saved captures from the repository root, run the following commands.

```sh
root=evidence/interaction/menu/finish
python3 scripts/verify-menu-tones.py "$root/macos/tones" --finish --check-recorded
python3 scripts/verify-menu-native-tree.py "$root/macos" --reduced --check-recorded
for theme in light dark; do
    python3 scripts/verify-menu-tree.py "$root/linux/$theme" "$theme" --opaque --solid-trigger --check-recorded
done
python3 -m unittest scripts.test_menu_finish
```
