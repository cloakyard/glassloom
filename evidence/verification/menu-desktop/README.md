# Menu tracking on Linux and Windows

The same 30 stops in the [SwiftUI Layers replay](../../../reference/interaction/MenuReplay.swift) matched all 240 Linux and 60 Windows observations for actions, open state and active row. Each of the ten windows also passed five client steps after the last Escape. All returned focus to Layers on dismissal.

The [Linux driver](../../../ports/linux/menu_tracking.py) ran on 28 December 2026 in Debian 13 ARM64 containers with Mesa 25.0.7 llvmpipe software Vulkan. X11 used Openbox on Xvfb with xdotool. Wayland used Sway with a virtual pointer and wtype. AT-SPI set the initial and restored focus, then inspected the controls after each action. The [Windows driver](../../../ports/windows/overlays.py) used local mouse and keyboard messages and UI Automation on [Windows Server 2022 build 20348](../../interaction/menu/windows/environment.json) at 96 DPI. These runs used software rendering. The guest Windows 11 replay and Ubuntu VM are separate studies.

The reference used a key 360 × 340 pt window on macOS 27.2.1 (26B131) at 2× with Keyboard Navigation enabled. Increase Contrast, Reduce Motion and Reduce Transparency were off. Linux and Windows used matching logical dimensions and teal background, normal display settings and simulated input. Host accessibility settings and physical keyboard behavior were not measured on either target.

## Selection and focus

- Down selected Depth contours at y = 122 pt, skipped disabled Currents and moved to Soundings at 170 pt. Another Down reached Reset view at 205 pt. A repeated Down stayed there. Up and Return chose Soundings once. Hover and click chose it again.
- Clicking Currents left the menu open and the callback count at two. Escape and an outside click each dismissed it. Space reopened the menu and Down followed by Return chose Depth contours.
- A held press on Depth contours dragged to Reset view and invoked it once. Leaving the menu on a second hold removed the highlight. Releasing outside left the panel open with focus on the menu. Escape returned focus to the button and preserved the fourth receipt.
- Two additional accessible opens produced one Soundings and one Depth contours receipt. Linux moved to Soundings with Down twice, Windows used UI Automation focus. Both used Return and then an assistive action for the last command. The disabled row offered no invocation.

## Screen comparison

The [grader](../../../scripts/verify-menu-desktop.py) checks the focus ring, visible panel and highlighted row independently of accessibility. It converts SwiftUI’s embedded profile to sRGB and averages each 2 × 2 block for comparison at one sample per point. The [measurements](results.json) give mean absolute RGB error out of 255 over a common 126 × 117 pt panel rectangle at each open native stop. Wayland captures include the compositor pointer.

| Desktop | Light | Dark |
| --- | ---: | ---: |
| X11 1× | 17.693 | 11.727 |
| X11 2× | 17.949 | 11.649 |
| Wayland 1× | 18.073 | 12.105 |
| Wayland 2× | 18.330 | 12.028 |
| Windows 1× | 17.797 | 10.441 |

Every highlight was 24 pt high with the same vertical center as SwiftUI. Width differed by platform. Linux used 123 pt, Windows 112 pt and SwiftUI 116 pt. The [Linux Light](light/x11-1.png) and [Dark](dark/wayland-2.png) strips retain each distinct RGB frame in first-seen order. Adjacent JSON files map all steps back to frames by SHA-256.

## Limits and reproduction

The flat desktop opener has no timed reveal by default. This comparison checks motion at press, drag, leave and release. The [nested replay](../../interaction/menu/tree/previews/README.md) adds 176 AT-SPI and 14 UI Automation stops for child panels, skipped commands and keyboard return. [Linux first-paint timing](../../interaction/menu/first-open/README.md) and [Windows first-paint timing](../../interaction/menu/windows-startup/README.md) are separate. Full submenu trajectories, physical input, typeahead differences, speech and exact optical agreement remain open.

Run the first two commands offline with NumPy and Pillow. The last command uses Docker for fresh Linux runs and writes the new strips and measurements into a scratch directory.

```sh
python3 scripts/verify-menu-desktop.py
python3 -m unittest scripts.test_menu_desktop
scripts/compare-linux --menu --tracking "$(mktemp -d)"
```
