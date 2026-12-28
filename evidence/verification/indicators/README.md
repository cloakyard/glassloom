# ProgressView and Gauge on four platforms

The December 28, 2026 comparison covers a read-only progress bar and a capacity gauge. A host changes the readings. Keyboard focus belongs to the host's controls. The [grader](../../../scripts/verify-indicator-parity.py) uses the original desktop images and accessibility records, a fresh three-engine browser replay and the [SwiftUI mobile measurements](../../interaction/apple-27/catalog/indicators-all.json).

## Desktop

The [SwiftUI reference](../../../reference/interaction/IndicatorsReference.swift) on macOS 27.2.1 (26B131) shows linear and circular styles of both indicators on teal. The [host](../../../reference/interaction/IndicatorsReplay.swift) supplies 12 readings including 1%, 99%, completion, reversal, two rose tints and two returns to zero. We regraded 576 settled crops and their corresponding external value readings. The largest disagreement below counts pixels classified as filled on only one side of a comparison, within each control’s own visible bounds.

| Platform and input | Largest fill disagreement | Focus and accessibility |
| --- | ---: | --- |
| [Mac](../../interaction/indicators/results.json), 2×, light and dark, host commands | 1.929% | The Mac replay ended in a key window. Both applications exposed four read-only values without actions. SwiftUI exposed the gauges as AXUnknown. Glassloom used AXLevelIndicator. |
| Linux, [light](../../interaction/indicators/linux/light/results.json) and [dark](../../interaction/indicators/linux/dark/results.json), X11 and Wayland at 1× and 2×, llvmpipe, scripted keys | 1.758% | AT-SPI distinguished level bars from progress bars. Both reported the supplied value and range. The four standalone configurations per theme record the backend and adapter, without an OS build. |
| [Windows Server 2022](../../interaction/indicators/windows/environment.json) build 20348, 96 DPI, [light](../../interaction/indicators/windows/light/results.json) and [dark](../../interaction/indicators/windows/dark/results.json), scripted host edits | 1.855% | UI Automation exposed four named read-only ProgressBar ranges. None took keyboard focus. |

In the [separate linked scene](../../interaction/ranges/), 72 X11 and 66 Windows observations followed pointer, keyboard and accessibility input. The gauge tracked the current value without taking focus, including when a disabled slider handed focus to the stepper. The linked Linux run used Debian 13 on Xvfb.

For [unknown totals](../../interaction/activity/results.json), the Mac bar and spinner repeated every 1,900 ms and 800 ms, matching SwiftUI. Windows measured 1,895–1,900 ms and 800 ms. [Linux](../../interaction/activity/linux/) samples distinguish motion, stillness and restart without measuring periods. The gauges retained their previous readings while progress was busy. The [timer replay](../../interaction/timed/) also checks countdown, interruption and a stationary value after the old deadline. See [the full comparison](../../../docs/research.md#progress-and-capacity) for the circular tint error and sampling limits.

## Compact controls on Web

The [SwiftUI trip scene](../../../reference/catalog/ResponsePage.swift) on iPhone 17 and iPad A16 simulators (iOS and iPadOS 27.3, 24C64) used XCTest to move Distance and Fuel from 25% to 75%. Both tracks measured 288 × 4 pt. The [Web replay](../../../site/scripts/test-indicator-parity.mjs) ran the exported `setIndicator` helper and shipped stylesheet in headless Chromium, WebKit and Firefox on macOS 27.3.1 (26C91) with a 2× viewport. It used native progress and meter elements, keyboard input, mouse clicks and simulated taps. Replaying the extracted `glassloom-22a8ab0343c0ae09` package produced the same images and traces as the source modules.

| Appearance | 25% | 75% | Right to left at 75% |
| --- | --- | --- | --- |
| Light | ![Light quarter](web/chromium/light/quarter.png) | ![Light three quarters](web/chromium/light/three-quarters.png) | ![Light right to left](web/chromium/light/rtl.png) |
| Dark | ![Dark quarter](web/chromium/dark/quarter.png) | ![Dark three quarters](web/chromium/dark/three-quarters.png) | ![Dark right to left](web/chromium/dark/rtl.png) |

The six browser and appearance combinations produced 156 grouped readings. All three engines painted 72 and 216 CSS pixels at the two SwiftUI values. Interior colors differed by at most two levels per RGB channel. Another 12 samples used the plain 65% progress bar. Its iPhone width was 240 pt, compared with 240.5 or 241 CSS pixels on Web. The iPad and all three browsers measured 512 at tablet width.

- [Chromium](web/chromium/light/trace.json) also exposed the names, roles, units, limits and current readings on the browser accessibility tree. The progress value disappeared for an unknown total and returned on resume.
- [WebKit](web/webkit/dark/trace.json) used Option-Tab and [Firefox](web/firefox/dark/trace.json) and Chromium used Tab. Traversal skipped both indicators in either direction. Space on Change and a subsequent tap changed the readings. Clicking or tapping the bars never edited them.
- Nine host updates per run advanced, reversed and returned to zero. Each replaced an earlier destination before paint. Values matched immediately and at the next animation callback. The final image was empty. This tests host-supplied changes. Browser interpolation, indeterminate animation cadence and physical display timing remain unmeasured.

The desktop and compact styles have different zero states. Desktop progress keeps a colored cap. Compact progress and both linear gauges empty completely. Spoken announcements, system-wide Reduce Motion, custom circular tints, additional labeled styles, high-DPI Windows and hardware scaling remain open.

## Repeat

With the Python measurement dependencies installed, recheck all recorded inputs from the repository root.

```sh
python3 scripts/verify-indicator-parity.py
python3 -m unittest discover -s scripts -p "test_indicator*.py"
```

With the site dependencies and Playwright browsers installed, repeat the browser checks. To test a ZIP, pass its extracted versioned module directory after the output directory.

```sh
node site/scripts/test-indicator-parity.mjs target/indicator-web
python3 scripts/verify-indicator-parity.py --web-only --web-dir target/indicator-web
```
