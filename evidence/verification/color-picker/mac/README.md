# Color editing and attached popovers on macOS

[112 recorded states](results.json) · [Light](light/states.json) · [Dark](dark/states.json) · [SwiftUI colors](swiftui/states.json)

The [palette example](../../../../crates/glassloom/examples/palette/scene.rs) ran on an Apple M2 Max, [macOS 27.3.1 and Xcode 27.3](host.txt), on December 29, 2026. A hidden 760 × 540 pt window rendered at 2× with Metal. The recorder activated GPUI in process, injected mouse and keyboard events and invoked AppKit accessibility actions on the mounted controls. Contrast, Reduce Motion and Reduce Transparency were off. Shared PNGs represent byte-identical frames in the same appearance.

## ColorPicker

The [SwiftUI view](../../../../reference/interaction/PalettePopover.swift) binds the system picker and preview to one color. This run assigned the four colors directly to that binding, captured the hidden view at 2× and converted the bitmap to sRGB. The [older 1× study](../../../interaction/palette/README.md) on macOS 26.7.3 separately opened the system color panel and changed its value. The current comparison measures the resulting preview over white and black. It makes no claim that the anchored editor resembles the system panel.

| Maximum absolute difference from SwiftUI, out of 255 | Channel median | Any pixel |
| --- | ---: | ---: |
| [Initial tint](light/start.png) | 0 | 0 |
| [Red at maximum](dark/red.png) | 1 | 1 |
| [Opacity 128](light/half.png) | 1 | 2 |
| [Opacity zero](dark/clear.png) | 0 | 1 |

Across two appearances, four colors and two 60 × 40 pixel samples, all 38,400 paired pixels were within two code values of the native images. Both previews must independently match the expected sRGB composite to within one code value.

Each appearance has 56 states. The [shared 40 steps](../../../../ports/palette.steps) check keyboard wrap, pointer edits, focus restoration, outside dismissal, Escape, Cancel, Done and Reset. The final 16 steps exercise accessible button presses, slider increments and an application update during an edit. With the opacity control hidden, the application sets RGBA to (10, 80, 50, 120). Cancel restores that [replacement](light/host-cancel.png). Done saves a new red value without changing alpha. [Reopening with opacity enabled](light/alpha-open.png) restores 120. The verifier checks the host preview, picker value, AppKit names and values, focus, painted slider rings, opacity track and the two independent counters. A mouse press at half opacity retains focus and hides the keyboard ring.

## Popover

The previous triangular arrow could point outside a clipped trigger. [Desktop popovers](../../../../crates/glassloom/src/popover.rs) now rotate one 32 × 13 pt curve onto each side, using the [Web profile](../../../../ports/web/popover.mjs). An arrow disappears when there is no room to keep its shoulders off the corners and its tip on the visible trigger.

The 264 × 216 pt content placement matches all five native rectangles in each appearance, including a 90 pt anchor move, in the [1× SwiftUI recordings](../../../interaction/palette/swiftui/light/frames.json). The 2× Mac replay also checks mirroring, flipping, corner clamping, consuming an outside press over Reset and restoring focus if the anchor disappears. Placement uses the inner controls and their painted swatch. The native sample has a taller swatch and no strength slider.

| Mean absolute arrow width error in pt | Earlier | Revised |
| --- | ---: | ---: |
| [Above](dark/above.png) | 5.50 | 1.09 |
| [Below](dark/below.png) | 5.36 | 0.91 |
| [Left](dark/left.png) | 5.36 | 0.96 |
| [Right](dark/right.png) | 5.23 | 0.96 |
| [Corner](dark/corner.png) | 5.36 | 0.91 |
| [Color editor](dark/edit.png) | 5.50 | 1.09 |

The [earlier Mac frames](before/above.png) used the same Metal recorder and panels. The native shape comes from SwiftUI detail popovers opened by XCTest on [iPhone 17](<../../button-ownership/iPhone/dark/testDialogs Detail popover.png>) and [iPad A16](<../../button-ownership/iPad/dark/testDialogs Detail popover.png>) simulators on iOS and iPadOS 27.3. The grader rotates each dark attachment strip toward the trigger and measures 11 scanlines at depths of 1 to 11 pt. The threshold is halfway between the center and outer red values on each scanline to account for the different shadow and backdrop. Each mean compares the 2× Mac profile to both 3× phone and 2× tablet profiles in logical points. This measures shape only.

Pending work includes wide gamut, display color management, enlarged text, translated labels, pointer drag timing, native reveal curves, VoiceOver speech and physical input. The hidden window cannot reproduce system menu tracking or presentation latency.

## Reproduce

Use Python with NumPy and Pillow from the repository root. The archived comparison needs no window.

```sh
python3 scripts/verify-desktop-palette.py | diff -u evidence/verification/color-picker/mac/results.json -
python3 -m unittest scripts.test_desktop_palette
```

For fresh captures use a 2× Mac display, the prepared Rust workspace and Xcode. Choose an unused directory.

```sh
python3 scripts/verify-desktop-palette.py --capture target/palette-comparison
```
