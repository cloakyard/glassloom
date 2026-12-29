# Toolbar spacing and More on Windows and Ubuntu

Both ARM64 desktops ran the [same toolbar scene](../../../../crates/glassloom/examples/adaptive_toolbar/overflow.rs) as the [Mac study](../mac/README.md). The 640 × 280 window stays still while the toolbar pane changes width. Each frame pairs a screenshot with command receipts, keyboard focus, enabled states and accessibility bounds. Tests ran in Light appearance on December 29, 2026.

| Host | Input and graphics | Frames | Commands | SwiftUI centers | Largest difference |
| --- | --- | ---: | ---: | ---: | ---: |
| [Windows 11 build 26300.10251](windows/results.json) | 96 dpi, VirtIO 3D, D3D11, SendKeys, mouse and UI Automation | 130 | 20 | 76 | 1.5 px |
| [Ubuntu 26.10](ubuntu/results.json) | X11 at 1× on Xvfb, Mesa software Vulkan, xdotool and AT-SPI | 130 | 20 | 76 | 1.5 px |

For the trailing toolbar, the [SwiftUI reference](../../../interaction/adaptive-toolbar/swiftui/host.txt) is macOS 26.7.3 at 1× with reduced motion and transparency. The sequence starts at 640 pt, narrows to 200 pt and returns to 640. Half the comparisons mirror the recorded horizontal positions. The bottom placement, custom commands and changes in keyboard focus use the [Mac replay](../mac/light/ltr/custom.json) on macOS 27.3.1. Matching synthetic marker centers tests placement inside real 36 pt buttons. It does not establish a match for the glyphs or the moving material.

## What changed

- A focusable parent could steal focus from Pin when the user clicked disabled Copy or the space between groups. The [Debian preflight](before/linux.json) reproduced the lost focus in both directions. The toolbar now consumes the default focus behavior of these presses. Pin stays focused through the [disabled click](ubuntu/fixed-ltr/disabled.png) and [spacer click](ubuntu/fixed-ltr/gap.png). A following Space fires Pin exactly once. The grader checks that the button visibly changes on press and again on release.
- Windows [exposed the commands individually](before/windows.json). UI Automation now groups the inline buttons and More under a horizontal toolbar. The [leading title](windows/native-ltr/states.json) precedes the command group in reading order. Leading content retains its own accessibility peers. While the modal menu is visible, UI Automation exposes just the popup. The verifier continues to check the underlying toolbar paint at its last visible bounds. The Linux tree retains its toolbar.
- A fixed 10.5 pt gap and paired flexible spaces run in both directions. When all three flexible groups fit, the center marker sits exactly halfway between its neighbors. Save remains inline at 232 pt. It moves to More below 232 and returns at 244. Windows rounds at 96 dpi, so the widths just below those thresholds are 231 and 243. Linux uses 231.5 and 243.5.
- Both guests exercise the [mirrored submenu](windows/custom-rtl/skip.png), skip disabled Copy, dispatch Share and restore the inline target after resizing. Neither changing the command set under a held pointer nor releasing it later invokes a replacement. Invoking Share via Windows UI Automation moves focus to Share. On Linux the accessibility action leaves focus on Pin. On both guests the menu trigger regains focus after a mouse or accessibility selection.

## Replay

Use Python with NumPy and Pillow from the repository root. These commands check the saved evidence without a VM.

```sh
for guest in windows ubuntu; do
  dir="evidence/verification/toolbar-overflow/guests/$guest"
  python3 scripts/verify-toolbar-guests.py --captures "$dir" | diff -u "$dir/results.json" -
done
python3 -m unittest scripts.test_toolbar_guests
```

To capture fresh results, build the adaptive_toolbar example on the [Windows](../../../../ports/windows/arm64.md) or [Linux](../../../../ports/linux/Cargo.toml) path. Produce a plan on the host with the reference files available. Copy the appropriate plan, driver and executable to a signed-in desktop. Use a new output directory. On Windows keep the app in the foreground and leave the mouse and keyboard idle.

```sh
python3 scripts/verify-toolbar-guests.py --plan linux.json
python3 scripts/verify-toolbar-guests.py --plan windows.json --windows
scripts/capture-search-linux --toolbar linux.json toolbar-study ./adaptive_toolbar
```

```powershell
.\ports\windows\search-panel.ps1 -Executable .\adaptive_toolbar.exe -Plan .\windows.json -OutputDirectory .\toolbar-study
```

Run the verifier with `--captures toolbar-study` after transferring the output back. The guest results cover the specified scales, appearance and synthetic input. Dark guest rendering, native Wayland, spoken screen reader output, physical touch, frame pacing and hardware GPU timing remain open.
