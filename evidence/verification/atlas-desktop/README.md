# Adaptive Atlas on desktop

[Measurements](results.json) · [Input and image checks](../../../scripts/verify-atlas-desktop.py) · [SwiftUI tests](../../../reference/catalog/CatalogTests.swift) · [Native captures](../atlas-adaptive/native)

## The same controls move with their content

Atlas uses `GlassTabView` with two `GlassTabSection` groups, one bottom accessory and a live `GlassArrangementView`. Its study switch selects the existing touch motion profile for desktop pointer input. The compact and regular probes send the same 310 × 240 pt proposal to both layout policies. They use 0 pt minima for the labels and a one-half fraction. The normal route page keeps the example's own chart and detail minima.

The host now has two explicit layout choices. `.compact(true)` unmounts the companion, giving the primary the full slot. With compact off, `.axis(Axis::Horizontal)` or `.axis(Axis::Vertical)` pins the split and any fallback overlay. Omitting both preserves automatic layout. A child that needs to survive being unmounted should keep its state in the host.

## What we verified

| Run | Input | Observations |
| --- | --- | ---: |
| [macOS 27.3.1 light](mac/light/states.json) and [dark](mac/dark/states.json), Apple M2 Max, Metal at 2× | Hidden GPUI window, pointer, keys, AppKit accessibility actions | 124 |
| [Windows 11 ARM 26300.10251](windows/atlas/states.json), UTM at 1× | Pointer, SendKeys, UI Automation | 57 |
| [Ubuntu 26.10 ARM](ubuntu/atlas/states.json), UTM at 1× | X11 under Xvfb, software Vulkan, xdotool, AT-SPI | 57 |

The four runs cover 238 observations, 72 selection changes and 20 accessory activations. The shared sequence selects Route, uses Next stop, returns to Notes and uses the same action there. [Minimizing the bar](mac/dark/mini.png) moves the one 94 × 28 pt button from the row above the tabs into the strip. Each run checks three pointer presses and two accessibility actions against the binding and visible counter. The inline label uses proportional numerals. On Mac its changing width shifts the button by up to 1.5 pt. The hit bounds move with it.

Hiding the selected Forecast section removes it from the accessibility tree. Notes temporarily takes over while the host retains the Tides key. Restoring the section recovers Tides. Reordering Logbook changes the arrow traversal. The checks compare the section and item labels, selected and focused peers, tab bounds, visible accent, selection fill and destination. AppKit now exposes named tab groups with radio buttons. Windows UI Automation reports each tab’s content bounds inside the 2 pt focus border. AX and AT-SPI include the border. The reported centers agree within 1 pt of the expected targets. The Mac replay also presses a tab via AppKit twice, checks that reselection emits no change, then returns to Notes. The hidden window starts that spring on the first draw. Separate observations verify the settled label.

The [drag study](windows/atlas/reach.png) separates the preview from the committed selection. It holds Notes, previews Weather, presses Escape and releases. The second drag crosses both groups, reverses and commits Route. Home overrides the last drag before mouse-up. Pixel probes follow the accent, measure the label growing under the held lens and check its return to resting width. Across the 28 held samples the label ink widened 11.8% to 17.2%. The grader measures signed blue excess across each label so colored fringes from subpixel antialiasing on Linux cancel out. The editor stays visible during preview. The image checks also locate the chart in both split directions and both overlay positions, including right-to-left layout.

## SwiftUI comparison

The iPhone 17 and iPad A16 simulators used XCTest touch on iOS and iPadOS 27.3 (24C64), light and dark, with standard motion, transparency and contrast. The verifier checks 12 images against [the original sequence](../../interaction/apple-27/catalog/0.3/sequence) and requires both directed tests to pass. In `testArrangement`, Primary returns to center after Companion disappears. At regular width the two frame centers are 77.5 pt either side of center. The image checks use a 2 pt tolerance for the horizontal offset of each visible label's ink, allowing for font bearings. The compact restoration also has to match the original ink center.

In `testTabActions`, selecting Saved or Library changes the content. The accessory acts on that destination and then on Map. The desktop study reproduces the two transitions with Atlas destinations. iPhone places tabs at the bottom and iPad shows the section at the top. Atlas exposes both section headers above a bottom dock and hides them when minimized.

## Readability and limits

[Original Mac dark Route](before-dark-route.png) used dark-appearance white text over the light sky. The example now switches the sky and title area with the host appearance. The check samples six label regions on the clear route screen using the 99th and 1st percentiles of relative luminance. [The revised Mac scene](mac/dark/route.png) lifts the Next stop crop ratio from 1.09 to 8.98 and the Logbook title from 1.15 to 6.17. All six Mac dark crops now exceed 6. The smallest ratio across hosts was 4.57 for the Ubuntu Forecast header. The ratios include antialiased text and the gradient. They flag regressions in these particular captures and cannot certify accessibility.

The VM captures use the light path built before the dark-only palette adjustment. Both Mac appearances were rerun after the change. Physical touch, physical guest GPUs, guest dark appearance, spoken feedback, intermediate frame pacing and exact mobile optical and spring parity remain open. The checks measure held and settled states. They cannot establish frame rates or a speed advantage over SwiftUI.

## Reproduce

Run these from the repository root with Python, NumPy and Pillow. The first two use the stored evidence.

```sh
python3 scripts/verify-atlas-desktop.py | diff -u evidence/verification/atlas-desktop/results.json -
python3 -m unittest scripts.test_atlas_desktop
python3 scripts/verify-atlas-desktop.py --plan /tmp/atlas.json
python3 scripts/verify-atlas-desktop.py --mac /tmp/atlas-mac
python3 scripts/verify-atlas-desktop.py --check-run /tmp/atlas-mac
scripts/check-tab-access --peer
```

Use an unused output directory for each capture. Run `scripts/capture-search-linux --atlas /tmp/atlas.json /tmp/atlas-guest /path/to/atlas` on Linux. On Windows pass the ARM64 Atlas executable, generated plan and output folder to [search-panel.ps1](../../../ports/windows/search-panel.ps1). Use `--check-run` with the guest output folder to grade that run independently. Each row of `states.json` points to its image. Identical pixels share a file within a run.
