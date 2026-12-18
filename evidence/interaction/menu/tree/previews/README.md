# Keyboard previews in nested glass menus

Pausing on Style opens its child while Style keeps keyboard focus. Down still goes to Soundings. Right enters the panel and selects Ink, skipping the disabled first command. The same rule applies to Weight. Entering a child changes the parent highlight from the accent to a neutral gray. Left returns to the parent without reopening the child.

## SwiftUI and GPUI

The [paired run](https://github.com/cloakyard/glassloom/actions/runs/49007043550) used macOS 26.7.3 (25G342), Xcode 26.6, a 640 × 340 pt key window at 1×, Reduce Motion and Reduce Transparency on, Increase Contrast and Keyboard Navigation off. The host exposed a Metal device. The menu used its opaque fallback. This measures input, layout and reduced appearance. Shadows, font rendering and the fallback palette still differ.

| Heavy selected before Return | SwiftUI | Glassloom before | Glassloom after |
| --- | --- | --- | --- |
| Light | [Reference](macos/quartz/light/swiftui/skip.png) | [Original](macos/before/light/gpui/skip.png) | [Revised](macos/quartz/light/gpui/skip.png) |
| Dark | [Reference](macos/quartz/dark/swiftui/skip.png) | [Original](macos/before/dark/gpui/skip.png) | [Revised](macos/quartz/dark/gpui/skip.png) |

The [first comparison](macos/before/results.json) showed a persistent trigger focus ring in GPUI, missing previews on Style and Weight, and a blue highlight on every ancestor. The original active rows measured 116, 81 and 71 pt wide. SwiftUI measured 147, 96 and 71 pt. Reserving one arrow column per panel and overlapping the 5 pt panel padding placed those rows at x = 98, 250 and 351 pt in both apps.

The [revised comparison](macos/after/results.json) matched 13 of 14 checkpoints per appearance with the original event constructor. The first run sampled most stops after 340 ms and the revised run after 600 ms. These are settled snapshots. They cannot establish an opening delay or animation duration. The [fixed-mask test](../../../../../scripts/test_menu_startup.py) compares both GPUI recordings with the same revised SwiftUI frames. It selects pixels below the trigger that changed by more than 45 in any channel from rest and weights all 11 open stops equally.

| Mean absolute RGB error out of 255 | Before | After |
| --- | ---: | ---: |
| Light | 45.74 | 14.66 |
| Dark | 54.45 | 34.53 |

The per-run JSON also gives the error over the union of each pair’s changed pixels. That region varies between runs. The fixed-mask table isolates the same reference area. The dark GPUI fallback remains visibly lighter than SwiftUI on this teal backdrop. Repeat on independent backdrops before adjusting shared material defaults.

### Text input

In the [separate input test](https://github.com/cloakyard/glassloom/actions/runs/49006799138), SwiftUI highlighted [Reset view](macos/typing/swiftui/appkit-so.png) for two standalone AppKit events and [Soundings](macos/typing/swiftui/quartz-so.png) for Quartz-backed events. Both were delivered through the same local application queue with 70 ms between letters. No command fired. The [final replay](macos/quartz/results.json) used Quartz-backed letters in both apps. It matched all 14 checkpoints in both appearances, including the active and neutral row bounds, visible panel counts, trigger focus, ring and action receipts. Return invoked Heavy once. Escape after reopening preserved that result.

The diagnostic also shows SwiftUI staying on Style for “ss” and choosing Reset view for a lone “o”. Glassloom cycles repeated initials and uses strict prefix matching. Those cases are outside the 14-stop comparison. A physical keyboard and other layouts remain to be tested.

## Linux and Windows

Each of the eight Linux windows passed 22 checkpoints, including two previews, moving to a sibling, keyboard entry, diagonal drag, invocation through AT-SPI and dismissal. At 1× the panels open to the right. The 2× windows put the trigger near the right edge and open to the left. The first AT-SPI samples for both previews precede the child appearing. The final snapshots confirm that the parent still owns focus.

| Linux software Vulkan | Light | Dark |
| --- | --- | --- |
| X11 | [1×](linux/light/x11-1.png) · [2×](linux/light/x11-2.png) | [1×](linux/dark/x11-1.png) · [2×](linux/dark/x11-2.png) |
| Wayland | [1×](linux/light/wayland-1.png) · [2×](linux/light/wayland-2.png) | [1×](linux/dark/wayland-1.png) · [2×](linux/dark/wayland-2.png) |

The [Windows replay](https://github.com/cloakyard/glassloom/actions/runs/49006200513) on Server 2022 at 96 DPI passed seven UI Automation checkpoints per appearance. Both first samples already showed the root. The [light](windows/light/observations.json) and [dark](windows/dark/observations.json) observations cover explicit entry, parent navigation, disabled rows and return to the trigger. They do not time keyboard previews or measure Narrator speech.

## Reproduce

Run from the repository root. Archive checks reproduce the saved differences as well as the passing comparisons.

```sh
root=evidence/interaction/menu/tree/previews
python3 scripts/verify-menu-native-tree.py "$root/macos/before" --reduced --baseline --check-recorded
python3 scripts/verify-menu-native-tree.py "$root/macos/after" --reduced --check-recorded
python3 scripts/verify-menu-native-tree.py "$root/macos/quartz" --reduced --check-recorded
python3 -m unittest discover -s scripts -p 'test_menu*.py'
for theme in light dark; do
    python3 scripts/verify-menu-tree.py "$root/linux/$theme" "$theme" --previews --check-recorded
    python3 scripts/verify-menu-tree.py "$root/windows/$theme" "$theme" --windows --previews --check-recorded
done
```

For new Mac recordings use `./scripts/compare-menu --tree --reduced` under the recorded conditions with a US keyboard layout. Use `./scripts/compare-menu --tree` for the separate 2× standard-transparency study with Keyboard Navigation on. The [workflow](../../../../../.github/workflows/macos-menu.yml) also runs the isolated SwiftUI input test.
