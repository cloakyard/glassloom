# Desktop slider comparison

On December 28, 2026 we compared the public slider with [SwiftUI](../../../reference/interaction/SliderReference.swift) on macOS 27.3.1 (26C91) and remeasured desktop captures. The [grader](../../../scripts/verify-slider-desktop.py) reads the original images and input traces before comparing the [results](results.json).

## Disable, block and resume on Mac

The standard disabled slider kept its blue fill and dimmed the whole thumb. SwiftUI kept the white thumb and muted the rail. The new macOS 27 treatment applies to the default translucent slider at standard contrast. Custom accents, custom tracks and opaque sliders keep their existing paths.

| Disabled | SwiftUI | Glassloom before | Glassloom after |
| --- | --- | --- | --- |
| Light | ![SwiftUI](light/swiftui/disabled.png) | ![Before](before/light/disabled.png) | ![After](light/gpui/disabled.png) |
| Dark | ![SwiftUI](dark/swiftui/disabled.png) | ![Before](before/dark/disabled.png) | ![After](dark/gpui/disabled.png) |

At 2× we sampled a 12 × 6 pt patch inside each thumb and two 50 × 4 pt stretches of rail away from both thumbs. Mean absolute error per RGB channel on the 0–255 scale fell from 81.279 to zero inside the light thumb and from 73.088 to zero inside the dark thumb. The worst fill or track error dropped from 26 to 0.667. Enabled strips remained identical across the change at rest, focus, after Right and on restoration. The surrounding pixels and other accessibility display preferences are outside this measurement.

With system Keyboard Navigation off, the external AX focus request succeeded on both controls. [Glassloom](light/gpui/input.json) reported a focused slider, drew a ring and took Right from 60% to 65%. [SwiftUI](light/swiftui/input.json) left focus on the window and stayed at 60%. This accounts for the different positions in the images. Disabling the Glassloom control returned focus to the window. While disabled both controls reported unavailable and rejected Right and AXIncrement without a value, callback or pixel change. After re-enabling, neither control took focus automatically. A fresh focus request and Right moved Glassloom another 5 points. AXIncrement then advanced both controls once by 5 percentage points. Repeat with Keyboard Navigation on to compare native focused recovery. A separate [AX client](ax.json) checked focus, limits, increment, decrement, snapping 73 to 75 and clamping −5 and 110 on the public example.

## Accessibility while idle

On December 30, 2026, the packaged 0.3 development app accepted a focus request on macOS 27.3.1 (26C91) while its window was covered. The slider acquired focus in Rust, but the external accessibility client still read an unfocused slider. With the display link idle there was no new paint to update the accessibility tree.

An accessibility action now marks the GPUI host layer for display before dispatching to Rust, since the action can remove its own control. AppKit can combine requests. No timer runs between actions. Three fresh launches of the public example and a clean consumer of the local registry packages matched [the expected slider readings](ax.json). Focus, increment, decrement, stepping and both clamps passed without a pointer event.

| Check | Result on the same Mac |
| --- | --- |
| [Tab peer](../../../reference/interaction/TabPeerCheck.m) | One host repaint request for an accessible press, zero for a clipped item. Three runs passed. |
| [Navigation](../../../scripts/verify-tab-access.py) | Four external presses across five states matched the saved SwiftUI selections. Maximum center differences were 3 pt horizontally and 0.5 pt vertically. |
| [Toolbar](../../../scripts/check-toolbar-access) | All eight buttons reported focus and applied the requested spacing. |
| [Settings](../../../.github/workflows/preferences-focus.yml) | With Keyboard Navigation on, 28 keyboard and assistive snapshots and 42 availability states passed. The pointer run used an uncovered test window. Both cancellations passed. |
| [Outline](../../../reference/interaction/OutlineRanges.m) | The client fetched only three rows to query the last three of 100,000, scroll and press the final row. |
| [Text](../../../reference/interaction/TextAX.swift) | Field and document hit testing, wrapping, scrolling, UTF-16 replacement and secure input passed. |

Run `scripts/check-tab-access --peer` without accessibility permission. With permission, `scripts/check-slider-access` checks the example and `python3 scripts/check-registry` checks the packaged macOS app. These checks exercise accessibility state and events. VoiceOver speech still needs a separate recording.

## Pointer and geometry

![SwiftUI and Glassloom rest, press, drag, hold and release](pointer/slider.png)

A fresh scripted mouse comparison produced width differences of 0, 0, 1, 1 and 0 pt. [Eight interruption events](pointer/slider.json) include reversals, both bounds, Escape and rejection of late movement and release. The [geometry study](../../interaction/apple-27/slider-geometry/geometry.json) and a fresh repeat agree for 60 thumb positions, 24 rail edges and 126 tick centers over three widths in both appearances. The [stepped study](../../interaction/apple-27/slider-stepped/results.json) records 32 drag legs and 256 value changes per mode. Smoothing reduced mean center error from 4.494 to 2.878 pt on the measured frame schedules. The study separately checks reduced motion.

## Portable windows

The 280 pt stepped SwiftUI rail places thumb centers at 10, 75, 140, 205 and 270 pt for each quarter of the range. Portable controls use a shorter 250 pt travel, so the comparison interpolates native positions at the actual accessible values without fitting the portable endpoints. We compare the pressed and released silhouettes with the 26 and 19 pt SwiftUI samples above. Different backgrounds and image cuts limit these to shape comparisons.

* [Linux light](../../interaction/slider/linux/0.3/light/results.json) and [dark](../../interaction/slider/linux/0.3/dark/results.json) cover X11 and Wayland, 1× and 2× on software Vulkan with llvmpipe. Across 48 positions the largest difference was 5 pt at the ends. All 24 sampled widths were within 2 pt. The eight windows each verify a snapped AT-SPI edit, keyboard adjustments, twelve mouse checkpoints including reversal, interruption and outside release, plus timed stretches and recoil in both directions. [Linked ranges](../../interaction/ranges/x11/) add 72 AT-SPI observations at four scales, including focus transfer, disabled input and recovery.
* [Windows light](../../interaction/slider/windows/light/results.json) and [dark](../../interaction/slider/windows/dark/results.json) cover UI Automation, snapping, keyboard input and restoration at 96 DPI. The [linked ranges](../../interaction/ranges/windows/) and [Windows 11 ARM64 UTM run](../../windows/arm64/README.md#native-controls) include 99 UI Automation observations with disabled focus transfer, keyboard recovery, Escape and pointer reversals. The ARM run adds 17 injected touch and 13 pen observations. Across 36 held, reversed and restored samples, centers differed by at most 3 pt and widths by 2 pt. Scale messages for 120, 144 and 192 DPI ran on the 96 DPI desktop.

Portable results reuse archived observations. The standalone archives do not identify every OS build. Matching endpoints does not establish Windows intermediate timing. Native keyboard focus after deactivation, spoken output, physical pen and touch, physical display moves and cross-platform material agreement remain open.

## Repeat

Run the archive check from the repository root with the Python measurement dependencies installed.

```sh
python3 scripts/verify-slider-desktop.py --check-recorded
```

For new Mac observations, use a 2× macOS 27 display with standard appearance preferences, Keyboard Navigation off and existing Accessibility and Screen Recording access. Keep the comparison windows in front.

```sh
scripts/compare-slider-focus
scripts/check-slider-access
scripts/compare-pointer
scripts/compare-slider-motion --geometry
```
