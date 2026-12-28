# ARM64 guest checks for Glassloom 0.3

On December 28, 2026, the Windows 11 and Ubuntu builds selected the same dates
through all 60 steps of [Almanac](../../../ports/almanac.steps). Both guests ran
in UTM 5.0.9 on macOS 27.3.1, one at a time. The Rust sources were at
`a40bbb36a`. The [SwiftUI comparison](../date-picker/README.md) uses the macOS
27.3.1 graphical picker at 2×.

| Guest and renderer | Input and coverage | Largest marker difference on either axis |
| --- | --- | ---: |
| Windows 11 ARM64 build 26300.10251, D3D11, 96 DPI | Win32 mouse and keys, 60 client frames | 0.41 pt |
| Ubuntu 26.10 ARM64, GNOME XWayland, Mesa 26.2.4 lavapipe, 1× | UTM pointer and keys, 60 client frames with AT-SPI | 0.40 pt |
| Same Ubuntu guest, native Wayland, 1× | UTM pointer and keys, six compact selections with AT-SPI | Solid-fill centers matched XWayland horizontally |

The [results](results.json) cover month changes, leap day, disabled dates, the
upper limit, multiple selection, reset, menus, Help and clear to frosted changes.
The six compact positions matched the [corrected 1× Linux columns](../date-picker/linux-pitch/measurements.json)
on both guests. The width of the painted interior was 16 px. On native Wayland the
16 × 14 px interior was vertically centered inside each 16 × 16 AT-SPI target.
The [bounds](wayland/controls.json) and [leap day crop](wayland/smallLeap.png)
come from the same window. UTM exported the solid accent as RGB (0, 184, 255).
That sample checks geometry only. It does not establish color or motion parity.

## Text entry and touch in Windows

The [fresh fields replay](fields/results.json) matched the SwiftUI fixture in 10
plain and three protected states at 96 DPI. UI Automation and the painted edges
matched exactly in all six nonempty selections. The wave emoji and combining
accent survived edit and undo. Cut and copy left three password dots and the
previous clipboard text intact. The installed example gave the same graded
result. Neither run logged an expired element. [Injected failures](../../../scripts/test_windows_field_ranges.py)
exercise the retry path separately.

Win32 touch injection, keys and mouse reproduced all 22 [switch](../../windows/arm64/desktop/contacts/switch)
and 16 [editor](../../windows/arm64/desktop/contacts/touch_edit) PNGs byte for
byte. The parsed UIA readings and callback sequences also matched the retained
files. The switch delivered seven changes in 21 measured states including
reversal, Escape, a second contact and disablement. The editor produced 25
selection changes over 15 releases. The switch uses reduced motion to isolate
thumb position. This run does not measure spring timing or speech.

## Regrade from the repository root

```sh
archive=evidence/verification/arm-replay
python3 scripts/verify-vm-almanac.py --archive "$archive"
python3 scripts/test_date_picker.py
python3 scripts/verify-windows-fields.py "$archive/fields" --check-recorded
python3 -m unittest scripts.test_windows_field_ranges
python3 ports/windows/touch_checks.py evidence/windows/arm64/desktop/contacts
```

The two tar archives store the original RGB pixels losslessly alongside the
window observations. The grader checks each platform against the expected dates
before comparing them to each other. It also compares six compact selection
centers with SwiftUI and checks the independent Wayland samples. The negative
tests displace either the painted marker or the AT-SPI bounds by one pixel.

For fresh Windows builds use [the ARM64 builder](../../../ports/windows/arm64.md)
with `fields almanac switch touch_edit`. Run
`scripts/record-studio-windows.py apps/almanac.exe win-calendar --almanac` and
`ports/windows/field_ranges.py apps/fields.exe win-fields` with Python in an
interactive desktop. The Windows ZIP SHA-256 was
`4ed5dfef2e2755b8d6a25b6854e2124ac9794597527a8137947d6e59428ff0f9`.

For Ubuntu follow [software Vulkan setup](../../../docs/integration.md#ubuntu-arm64-in-utm)
and build the pinned Linux port's `almanac` example. Its stripped ELF SHA-256 was
`4e2974c5eb53ae8b33ab0978d46af332f4a27b8129e139869bed272e7f146055`.
Use the private AT-SPI session. The GNOME run used XGetImage for client pixels
and UTM input in place of XTest to avoid granting remote desktop access. Each
step waited for the active Almanac window. Native Wayland used six separate
308 × 328 crops of the Arrival panel at client offset (24, 88).

To compare new full replays with the saved native Wayland samples, copy
`wayland/` into a fresh archive directory and supply the new Windows and Linux
capture directories in order with `--capture win-calendar linux-calendar`.
