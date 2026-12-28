# Aperture against SwiftUI Liquid Glass

[The newer scene turn comparison](turns/README.md) supersedes the resting tablet dimensions below. All three Web plates now match the 44 pt scene bar with 36 pt selections and full-height touch targets. The earlier measurements remain here for comparison.

**SwiftUI is on the left. Glassloom Web is on the right.** All views use the still Whitewater photograph, Clear, Circle, the default size and position, and no crosshair. Measurements use full-resolution simulator PNGs or the original layout bounds.

## Matching the three selection shapes

The stock SwiftUI segmented picker showed a second, thinner track inside the glass. On both simulators, switching the picker to `.tabs` still produced that track. For a closer design reference we kept the system TabView and built each lower group with one SwiftUI `.glassEffect(.regular, in: Capsule())` and a selection inset by 4 pt. The Web app uses the Glassloom tab dock for all three surfaces. The two lower controls keep radio semantics.

![iPhone 17 with the SwiftUI control study and the Web app](iphone-rows.webp)

![Landscape iPad A16 with the SwiftUI control study and the Web app](ipad-rows.webp)

| Simulator | SwiftUI scene bar / selection | SwiftUI value groups / selection | Web height / selection for all three |
| --- | --- | --- | --- |
| iPhone 17 | 62 / 54 pt | 62 / 54 pt | 62 / 54 CSS px |
| iPad A16 | 44 / 36 pt | 52 / 44 pt | 52 / 44 CSS px |

The [Web bounds](rows.json) show the same 4 px inset throughout. On iPad we chose the taller value controls as the common height to retain 44 px targets. The Web header follows the page margins, while SwiftUI puts the native tablet bar against the top safe area. Widths, tint, symbols and the lens rim still differ. WKWebView omits Full screen. The two lower groups on the left are custom SwiftUI compositions. This is a resting comparison in dark appearance. The [offline tests](../../../../site/scripts/test-aperture.mjs) exercise pointer, touch and keyboard behavior separately. Matched Apple and Web motion and physical-device input remain open.

To reproduce these layouts, follow the steps below with revision `36913aa94` for the Web build and this page’s [SwiftUI fixture](Reference.swift) with `-rows` for the native group study. Use `-web` for the Web run.

## Lens calibration before the control redesign

The following images preserve the earlier layout used to calibrate the lens interior and rim.

### iPhone 17 · iOS 27.3 · 402 × 874 pt at 3×

![Native and Web phone views with scene tabs below the material and shape pickers](iphone.webp)

### iPad A16 · iPadOS 27.3 · 1180 × 820 pt at 2×

![Native and Web landscape tablet views with a centered row of scene names above the lens](ipad.webp)

## What changed

The lens interior moved closer to SwiftUI on both devices. The rim still has a larger error and a brighter edge. The title, symbols, button widths and shadows also differ. WKWebView omits the full-screen action in these captures.

| Device | Interior RGB error, earlier → revised | Outer 2 pt RGB error, earlier → revised | Center detail, SwiftUI / earlier / revised |
| --- | ---: | ---: | ---: |
| iPhone | 15.78 → 6.20 | 19.55 → 17.27 | 4.18 / 6.29 / 4.15 |
| iPad | 13.15 → 5.82 | 18.10 → 16.16 | 3.59 / 5.86 / 3.55 |

[Measurements](metrics.json) use mean absolute differences across RGB channels in 8-bit code values. Lower error means closer pixel values. The interior excludes the outer 2 pt. Center detail measures local contrast more than 35 pt inside the edge. It averages absolute horizontal and vertical differences one point apart in gray values (0.2126 R + 0.7152 G + 0.0722 B). We also checked the background more than 150 pt from the center between y = 145 and 550. Its error stayed at 5.19 on iPhone and 1.11 on iPad, so differences in image sampling contribute to the lens measurements.

The circle center is at 54% of the width and 42% of the height. Its diameter is 257.28 pt on iPhone and 270 pt on iPad. The phone’s native bar measures approximately 280 × 62 pt at (61, 791). Glassloom’s tab group has that same box, with 54 pt high targets. On iPad the native bar measures 345 × 44 pt at (417.5, 10) and uses text alone. The Web group measures 345 × 52 at (417.5, 6). Its [glass layer](../../../../ports/web/dock-lens.mjs) trims 4 px above and below while retaining 44 px touch targets. Native tab widths are 121.5, 106.5 and 109 pt. Web widths are 121.25, 106.56 and 109.19 CSS px.

## Conditions and limits

On December 28, 2026, we used macOS 27.3.1, Xcode 27.3 and Simulator build 24C64. The apps ran full screen in dark appearance with standard motion and hidden status bars. SwiftUI used a system TabView, segmented Pickers and a clear glass circle. The revised offline app ran in WKWebView with WebGL 2. A script switched off the crosshair. These resting frames use no pointer or touch. The earlier phone capture predates the scene tabs and its renderer was unrecorded. The earlier tablet capture used a first version of the tabs with WebGL 2. The two revised views used the same HTML file. File hashes are in the measurements.

XCUITest separately dragged the native phone tab selection to Blue hour and the material selection to Regular. This comparison covers one resting Clear frame per build and device. It leaves paired motion, other materials, moving footage, accessibility settings, physical touch, trackpad input and hardware performance unverified.

The Web touch replay passed all four XCTest checks across both simulators. We inspected the six attachments after rotation and Settings dismissal. Neither capture showed a keyboard focus outline on the settings button after touch. Both devices used WebGL 2. WebGPU was unavailable.

## Repeat the comparison

1. Use revision `65e39177f` for the measured layout. From the repository root, run `npm --prefix site ci` and `npm --prefix site run build:aperture` with the [project Node version](../../../../site/.node-version).
2. Create an iOS 27 SwiftUI app in Xcode. Replace the generated Swift files with [Reference.swift](Reference.swift). Add `target/Aperture.html`, `crates/glassloom/examples/fieldwork/coast.jpg`, `crates/glassloom/examples/fieldwork/river.jpg` and `crates/glassloom/examples/aperture/prism.jpg` to Copy Bundle Resources. Use portrait on iPhone and landscape on iPad, full screen. The source combines the two capture layouts into a static reference. Its native buttons and pickers illustrate the initial state. The lens stays clear and circular.
3. Run each simulator separately. Save a PNG after the native screen settles, then relaunch with the `-web` scheme argument and save another once the glass appears. Check Lens settings for WebGL 2 after saving. Preserve the full screen without device bezels. Rotate tablet captures if needed so both are 2360 × 1640 px. Phone captures are 1206 × 2622 px.
4. With Python 3, Pillow and NumPy installed, run the [measurement script](compare.py) against your full-size pair. The original earlier builds are identified by hash only.

```sh
python3 evidence/interaction/aperture/swiftui-27/compare.py iphone native-phone.png web-phone.png
python3 evidence/interaction/aperture/swiftui-27/compare.py ipad native-pad.png web-pad.png
```
