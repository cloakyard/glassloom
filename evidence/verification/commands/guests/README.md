# Field Notes commands on Windows and Ubuntu

[Windows results](windows/results.json) · [Ubuntu results](ubuntu/results.json) · [Mac comparison](../mac/README.md) · [SwiftUI menus](../../../interaction/notebook/swiftui/frames.json)

On December 29, 2026 the [notebook example](../../../../crates/glassloom/examples/notebook.rs) ran in one foreground window on each ARM64 guest in UTM. Both used the light appearance at 1×. Windows 11 build 26300.10251 used SendKeys, pointer events and UI Automation at 96 dpi. Ubuntu 26.10 used X11 on Xvfb, Mesa software Vulkan, xdotool and AT-SPI.

| Recorded check | [Windows](windows/notebook/states.json) | [Ubuntu](ubuntu/notebook/states.json) |
| --- | ---: | ---: |
| States including open and closed menus | 38 | 38 |
| Open menus | 16 | 16 |
| Accessible rows, including repeats | 44 | 44 |
| Highlighted rows | 8 | 8 |
| Disabled rows | 6 | 6 |
| Largest horizontal offset of the first row from the equivalent Mac menu | 1 pt | 0 pt |

The [grader](../../../../scripts/verify-command-guests.py) checks rendered changes alongside text, archive entries, focus and accessible menu items. It uses the Mac menu layout and the SwiftUI command study for comparison. Windows and Linux use Control shortcuts in the window.

- **CommandMenu** switches Pin Note to Unpin Note and back. Archive Copy rejects shortcuts before pinning, after Mark Draft and after unpinning. End skips a disabled item and Escape returns to editing.
- **CommandGroup** places Mark Draft before the [divider and Save Snapshot](ubuntu/notebook/file.png). Control-P saves the current title and location. The [second archive](windows/notebook/send.png) adds Trip and River without overwriting North and Lake.
- **SidebarCommands** changes Hide Sidebar to [Show Sidebar](windows/notebook/return-menu.png). The menu and shortcut update the layout. The verifier also checks restored editor focus and bounds.

## Windows invocation failure

The first run highlighted [Archive Copy](before/last.png) but [invoking it](before/activate.png) left the archive empty. Focusing the permanent menu trigger blurred the temporary menu input and closed the popup before dispatch. The [original trace](before/states.json) also shows the lost title edit and incorrect snapshot. The [menu focus handler](../../../../crates/glassloom/src/menu/panel.rs) now keeps the active menu input focused during invocation. The same steps [saved the first copy](windows/notebook/activate.png) and [the edited snapshot](windows/notebook/snapshot.png). A regression test replays the failed invocation and requires the verifier to reject it.

These runs leave dark appearance, scaled displays, Wayland, multiple guest windows, system menu tracking, physical input, spoken feedback and frame timing open.

## Reproduce

Run from the repository root with Python 3, NumPy and Pillow.

```sh
for guest in windows ubuntu; do
  folder="evidence/verification/commands/guests/$guest"
  python3 scripts/verify-command-guests.py --captures "$folder" | diff -u "$folder/results.json" -
done
python3 -m unittest scripts.test_command_guests
python3 scripts/verify-command-guests.py --plan commands.json
```

For a fresh run, copy the plan and the matching notebook executable into a prepared guest. Use a new output directory. On Ubuntu run `scripts/capture-search-linux --commands commands.json command-study ./notebook`. On Windows run the following in PowerShell.

```powershell
.\ports\windows\search-panel.ps1 -Executable .\notebook.exe -Plan .\commands.json -OutputDirectory .\command-study
```

Return the directory to the repository host and run `python3 scripts/verify-command-guests.py --captures command-study`.
