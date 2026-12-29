# Search scopes, completions and recovery on Windows and Ubuntu

On December 29, 2026 the same Rust [example](../../../../crates/glassloom/examples/search.rs) ran in two UTM guests, one at a time. Each Light run passed 90 client images and 90 accessibility snapshots. The [Mac study](../mac/README.md) pairs the first 27 search steps with SwiftUI, checks 21 more host transitions and compares the recovery layout with [SwiftUI localized states](../../unavailable/swiftui.json). The desktop guests replay those steps at 1×. The Mac comparison covers both appearances at 2×.

| Guest and input | Search | Recovery |
| --- | --- | --- |
| [Windows 11 ARM64 build 26300.10251](windows/results.json) at 96 dpi, Direct3D, SendKeys, pointer and UI Automation | 48 states, 11 painted highlights | 6 invokes, 3 Tab then Space, 3 wheel then click |
| [Ubuntu 26.10 ARM64](ubuntu/results.json) on Xvfb, Mesa software Vulkan, xdotool and AT-SPI | 48 states, 11 painted highlights | 6 invokes, 3 Tab then Space, 3 wheel then click |

## What passed

- The query, selected scope, result count, focus, submitted completions and presentation state matched the [Mac replay](../mac/light/water.json). Each intentional completion sends one callback. The saved SwiftUI run sent two on one path. Selecting Water at launch, changing scope in the host, repeating a selection and rejecting an invalid index preserved the expected cursor and filtering. A press on Lake followed by new text could not activate its replacement, Larch, until a new click.
- Both accessibility APIs exposed the field, scope buttons, active suggestion and each available row. The 20 px scope fill and 284 × 24 px selected row aligned with the Mac geometry. The lowest white-on-highlight contrast was 4.697∶1. Result markers, custom swatch size and color came from the images independently of the tree.
- At 320 and 820 px wide, English, German and Arabic titles, descriptions and buttons stayed centered and separated. Vertical edges differed from SwiftUI by at most 1 px. The grader permits platform font widths to differ.
- With enlarged text in a 320 × 142 px window, Tab and wheel scrolling brought the button to y = 114 with all 24 px visible. Both methods produced the same dark text mask inside the action in each language. Compare [keyboard](ubuntu/key-de-320/below.png) with [wheel](ubuntu/wheel-de-320/below.png). Invoking the button removed the message, returned focus to Find places and accepted the next letter without clicking.

## Regression with a delayed capture

Before the change, Tab could focus an invisible button. Space still activated it. We ran the same Linux fixture twice on [Debian ARM64](focus/host.json) with a 1.6 s wait after Tab and the same 320 × 142 viewport. Only the shared recovery code changed between those binaries. The [old accessibility tree](focus/before/states.json) already said that the action was focused. The [new tree](focus/after/states.json) also gives its visible bounds.

| Language | Before, top of focused button | After, top of focused button |
| --- | ---: | ---: |
| English | [148 px](focus/before/en-below.png) | [114 px](focus/after/en-below.png) |
| German | [308 px](focus/before/de-below.png) | [114 px](focus/after/de-below.png) |
| Arabic | [188 px](focus/before/ar-below.png) | [114 px](focus/after/ar-below.png) |

The [shared control](../../../../crates/glassloom/src/search.rs) schedules one reveal on the next frame and rechecks that the action still has focus. This allows subsequent user scrolling. On software Vulkan the accessibility tree can report the new position before the first glass button has been presented. The Ubuntu driver waits for a changed image with a timeout. The grader also checks the printed label against the wheel path, so an accessibility update alone cannot pass.

## Replay the evidence

From the checkout with Python 3, NumPy and Pillow installed, run the Mac reference first. The guest grader checks the input order, state, accessible names, focus, bounds and captured pixels. A missing or blank frame fails the replay.

```sh
python3 scripts/verify-desktop-search.py
for host in windows ubuntu; do
    folder="evidence/verification/search-comparison/guests/$host"
    python3 scripts/verify-search-guests.py --captures "$folder" | diff -u "$folder/results.json" -
done
```

### Capture a new run

Build the search example with the desktop renderer for the guest. On Windows use an unlocked, disposable Light desktop with 100% scaling. Keep the test window in front throughout. The [driver](../../../../ports/windows/search-panel.ps1) sends input only while the example owns the foreground window. Use a fresh output directory.

```powershell
python scripts/verify-search-guests.py --plan plan.json
.\ports\windows\search-panel.ps1 -Executable .\search.exe -Plan .\plan.json -OutputDirectory .\search-study
```

On Ubuntu use the [Linux toolchain](../../../../docs/integration.md#linux-build-packages) with Xvfb, xauth, xdotool, Openbox, D-Bus, AT-SPI, Python GI, Pillow and Mesa software Vulkan. The [launcher](../../../../scripts/capture-search-linux) creates its own display and session bus. It accepts an optional executable path as its second argument.

```sh
scripts/capture-search-linux search-study ./search
python3 scripts/verify-search-guests.py --captures search-study
```

The tests measure settled states. They do not establish time to first paint, hardware performance, Dark appearance on either guest, Wayland behavior, spoken output, IME composition, physical touch or Arabic keyboard input. Arabic labels exercise layout with a Latin search term.
