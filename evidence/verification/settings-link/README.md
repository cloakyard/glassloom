# Returning to an open Settings window

The [SwiftUI reference](../../../reference/interaction/LibraryReference.swift) uses `SettingsLink`. The [Place Library example](../../../crates/glassloom/examples/library/scene.rs) connects its regular `GlassButton` to the same `GlassSettingsWindow` as the app command.

## What the link does

Filter the library to Pine, open Settings with the accessible button and replace Home with atlas. Bring the library forward without closing Settings. Press the link again. The original panel must come forward with the same native window ID, the edited profile and the insertion point in Profile. The replay never raises Settings directly.

Closing must return to the library with the filter intact and the field resigned. Typing **z** must leave both the field and the rendered library unchanged. A third press must reopen Settings with atlas still visible. Close it again and check that the same library receives focus. The [grader](../../../scripts/verify-library-settings-link.py) checks nine states per run. It compares the rendered summary independently of the field value exposed to accessibility. A covered Mac panel originally exposed the new value while still presenting the previous pixels. The capture now positions the small panel away from the center of the display.

## Native Mac comparison

On December 30, 2026, SwiftUI and Glassloom ran on macOS 27.3.1 (26C91) at 2× with Keyboard Navigation off. The [driver](../../../reference/interaction/LibrarySettingsReplay.swift) used process-targeted keys and AXPress in light and dark appearances. It set AXMain on the library once to bring it in front of the existing panel. The settings link remained an enabled button in all five library states. All [36 observations](mac/results.json) passed. SwiftUI reused the same window ID even after dismissal. Glassloom built a fresh view after dismissal while retaining the app-owned preferences.

| Measurement | Before | After | SwiftUI |
| --- | ---: | ---: | ---: |
| Open Settings origin, pt | 214, 168 | 214, 172 | 214, 172.5 |
| Size, pt | 442 × 28 | 111 × 24 | 110.5 × 24 |
| Light row error | 16.490 | 12.086 | 0 |
| Dark row error | 35.733 | 11.093 | 0 |

The previous button filled the available column. A regular button in a horizontal row now measures its own label and insets. Row error is the mean absolute difference per RGB channel on the 0–255 scale across the same 450 × 36 pt rectangle at (210, 164) after the stray key. The app retains its glass face and rim. SwiftUI’s default Settings action has a flatter fill, and the window backgrounds differ.

| Appearance | Before | After | SwiftUI |
| --- | --- | --- | --- |
| Light | [Library](before/light/guard.png) | [Library](mac/light/gpui/guard.png) | [Library](mac/light/swiftui/guard.png) |
| Dark | [Library](before/dark/guard.png) | [Library](mac/dark/gpui/guard.png) | [Library](mac/dark/swiftui/guard.png) |

## Windows 11 ARM

On build 26300.10251 in UTM at 96 DPI, [UI Automation and SendKeys](windows/observations.json) exercised an initial unfiltered window and the same nine checkpoints. The link measured 106 × 24 at (214, 172). The desktop font changed the width by 4.5 pt from SwiftUI. The [results](windows/results.json) confirm an unchanged library after typing **z** and identical rendered profile summaries on reactivation and reopening.

Run `ports/windows/settings-link.ps1 -Executable <library.exe> -OutputDirectory <new-folder>` in an isolated 96 DPI session. Grade with `python scripts/verify-library-settings-link.py <new-folder> --host windows`.

## Ubuntu ARM

On [Ubuntu 26.10 ARM64 in UTM](linux/host.json) the public library ran under Xvfb and Openbox at 1× with Mesa software Vulkan. AT-SPI supplied the link actions and xdotool supplied window and keyboard input. The [nine checkpoints](linux/observations.json) used an enabled button at (214, 172) measuring 108 × 24. All [rendered profile and focus checks](linux/results.json) passed.

Run `scripts/capture-search-linux --settings-link <new-folder> <library-binary>` in Ubuntu with Openbox, Xvfb, Mesa lavapipe, xdotool, Pillow and AT-SPI installed. Grade with `python3 scripts/verify-library-settings-link.py <new-folder> --host linux`. This additional Linux sequence covers X11. The separate [two-window recordings](../../interaction/library-settings-return/linux/light/) include Wayland.

## Reproduce

Use `scripts/compare-library --settings-link` on a Mac with screen recording and accessibility access. Recheck all 54 matched checkpoints across the six SwiftUI and desktop runs with `python3 scripts/verify-library-settings-link.py --check-recorded`. Run `python3 scripts/test_library_settings_link.py` to verify that the grader rejects a duplicated panel, stale pixels, lost focus and the previous full-width button.

These observations cover settled frames and command delivery. They do not measure window animation timing or speech. See the [separate Settings study](../../interaction/library-settings/results.json) for pointer activation and the [two-window study](../../interaction/library-settings-return/results.json) for independent searches.
