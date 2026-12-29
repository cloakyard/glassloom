# Color editing and popovers on Windows and Ubuntu

[Windows results](windows/results.json) · [Ubuntu results](ubuntu/results.json) · [Mac and SwiftUI study](../mac/README.md)

The [palette example](../../../../crates/glassloom/examples/palette.rs) ran in a 760 × 540 foreground window in two ARM64 UTM guests on December 29, 2026. Each used the light appearance at 1×. [Windows 11](windows/host.json) build 26300.10251 used SendKeys, pointer events and UI Automation at 96 dpi. [Ubuntu 26.10](ubuntu/host.json) used X11 on Xvfb, Mesa software Vulkan, xdotool and AT-SPI.

## ColorPicker

Each guest ran the [same 40 steps](../../../../ports/palette.steps) followed by 16 edits and focus changes. The [Windows](windows/palette/states.json) and [Ubuntu](ubuntu/palette/states.json) traces pair each image with the current selection, counters and accessible controls.

1. The first sequence exercises slider keys, pointer changes, focus wrap, Cancel, Done, Escape and Reset. The [half-opacity track](windows/palette/half.png) retains its focus ring after a pointer click on both guests. The hidden Mac window hides that ring.
2. In RGB-only mode an accessibility action opens Tint. F5 [replaces the host color](ubuntu/palette/host.png) mid-edit with RGBA (10, 80, 50, 120). Home changes red to zero. Invoking [Cancel](ubuntu/palette/host-cancel.png) restores the new host color.
3. The next accessible open and [Done](windows/palette/accept-ax.png) save (255, 80, 50, 120). Reopening with opacity visible restores 120. End takes opacity to 255 and [Escape](windows/palette/escape.png) discards the change. Each run ends with two commits and two resets.

The [verifier](../../../../scripts/verify-palette-guests.py) compares the initial preview, maximum red, half opacity and zero opacity over white and black. Each guest contributes 4,800 pixels in eight 30 × 20 rectangles. Each pixel is paired with all four corresponding [SwiftUI samples](../mac/swiftui/states.json) at 2×. Across 19,200 comparisons per guest, the largest absolute channel errors were 0, 1, 2 and 1 respectively on a 0–255 scale. This measures sRGB compositing only.

## Popover

The verifier checks 11 placements using the swatch and control bounds, including the five [SwiftUI content positions](../../../interaction/palette/swiftui/light/frames.json). The tests move the anchor by 90 pt, mirror, flip and [clamp near the corner](ubuntu/palette/corner.png). They also check outside dismissal, consumed clicks, anchor removal and focus recovery. AT-SPI exposes a dialog whose bounds are checked. The sampled Windows tree exposes buttons and sliders without that dialog node.

| Mean absolute arrow width error in pt | Windows | Ubuntu |
| --- | ---: | ---: |
| Below | 1.73 | 2.00 |
| Above | 1.91 | 2.00 |
| Left or right | 1.91 | 1.82 |
| Corner | 1.73 | 1.82 |
| Color editor | 1.55 | 1.55 |

Each value compares 11 scanlines with the dark iPhone and iPad 27.3 simulator profiles used in the [Mac comparison](../mac/README.md#popover). The verifier reverses light-image polarity and thresholds each scanline halfway between its center and outer values. This measures the shape of the arrow. Dark guest themes, fractional scale, Wayland, wide gamut, screen reader speech, physical gestures and reveal timing remain unverified here.

## Reproduce

From the repository root with Python 3, NumPy and Pillow, compare the archives and generate the input plan.

```sh
for guest in windows ubuntu; do
  folder="evidence/verification/color-picker/guests/$guest"
  python3 scripts/verify-palette-guests.py --captures "$folder" | diff -u "$folder/results.json" -
done
python3 -m unittest scripts.test_palette_guests
python3 scripts/verify-palette-guests.py --plan palette.json
```

For a fresh run copy the plan and the matching palette executable into a prepared guest. Use a new output directory. On Ubuntu run `scripts/capture-search-linux --palette palette.json tint ./palette`. On Windows run the following in PowerShell.

```powershell
.\ports\windows\search-panel.ps1 -Executable .\palette.exe -Plan .\palette.json -OutputDirectory .\tint
```

Return the directory to the repository host and run `python3 scripts/verify-palette-guests.py --captures tint`.
