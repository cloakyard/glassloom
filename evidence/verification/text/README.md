# Static Text

On December 28, 2026, the two static [Place Library text runs](../../../reference/interaction/LibraryReference.swift) passed across four targets. The [grader](../../../scripts/verify-text-parity.py) compares 442 rendered lines in 221 states against 26 SwiftUI windows. The 20 pt heading and 13 pt count have no animation, action or keyboard stop. Both update during navigation, filtering, resizing and restoration.

| Platform | States | Maximum heading width error | Maximum count width error | Minimum contrast |
| --- | ---: | ---: | ---: | ---: |
| macOS Metal at 2× | 26 | 0.5 pt | 0.5 pt | 14.47∶1 |
| Linux software Vulkan at 1× and 2× | 104 | 3.5 pt | 2.5 pt | 14.39∶1 |
| Windows at 96 DPI | 13 | 5 pt | 4.5 pt | 14.92∶1 |
| Web at 2× | 78 | 1 pt | 0.5 pt | 11.54∶1 |

[Results](linux/results.json) give maximum differences in x, y, width and height, in points. The same tolerances as [Link and Label](../links/README.md) apply to all four numbers, 1 pt on matched Mac typography and 5 pt on Linux and Windows. Contrast compares the strongest sampled text stroke against its background using sRGB relative luminance. This is static content on neutral backdrops. The test does not measure contrast over moving glass.

## Linux family and layout

On Debian 13 ARM64 the live [shaping probe](widths.csv) resolved the default UI family to the same face and advances as DejaVu Sans on all seven strings. The longest title measured 223.24 px against 196.5 pt for SwiftUI. The installed Nimbus Sans produced 198.76 px. It brought all five headings closer. For the shorter “4 places”, the advance error rose from 2.65 to 3.06 px. An advance includes side bearings and differs from visible ink.

[GlassTextStyle::system_family](../../../crates/glassloom/src/typography.rs) is an application opt-in. The [example](../../../crates/glassloom/examples/library/settings.rs) resolves the family once on startup and supplies it to both windows. For Linux’s DejaVu Sans fallback the helper selects Nimbus Sans when installed. Other Linux installations keep the resolved family. Mac and Windows continue to inherit their platform family. No fonts ship with this change.

The [previous Linux headings](../../interaction/library/linux/light/results.json) differed in visible width by up to 26.5 pt. After the substitution the largest error was 3.5 pt. The trade-off was up to 2.5 pt of vertical offset. X11 (Openbox and Xvfb) and Wayland (Sway) used llvmpipe with Mesa 25.0.7 at both scales and appearances. Each strip preserves all 13 rows, including [light X11](linux/light/x11-1.png) and [dark Wayland](linux/dark/wayland-2.png). The archive pairs the cropped RGB checksums with AT-SPI labels and Vision text read from the source windows. X11 sometimes exposed part of the older window before the second presented. The untimed replay keeps that first capture in the scratch directory and waits for the detail area to paint. The OCR crops now end before the adjacent review line.

## Input and scope

The [SwiftUI and Metal runs](../../interaction/library/results.json) used active windows on macOS 27.2.1 (26B131), both appearances at 2×, standard contrast, motion and transparency. [Windows Server 2022](../../interaction/library/windows/light/results.json) supplied the light run. Scripted pointer input, keyboard navigation and accessible actions changed Lake to Lagoon, Larch and Pine, then narrowed the window from 680 to 500 pt. Filtering changed “4 places” to “1 place”. A second window retained its own selection. AT-SPI and UI Automation reported text with no new focus stop. The earlier Metal recording reports AXWindow where SwiftUI reports the search field or outline. The static labels never received focus. SwiftUI exposes intrinsic text widths, while GlassText exposes the allocated row width.

The [packaged Web test](../../../scripts/test-text-parity.mjs) mounted the two real `.gl-text` runs with the same sizes and supplied the SwiftUI strings to Chromium, WebKit and Firefox on macOS 27.3.1 (26C91). It independently checked software screenshots, accessible text and keyboard traversal through surrounding inputs. Clicking the text never focused a label. [The excerpt](web/chromium/light/events.json) checked wrapping, ellipsis, full text selection, emphasis and RTL at 200%. The browser fixture tests text updates separately from the desktop navigation model. The [desktop typography study](../typography/desktop/README.md) adds 594 layout measurements across eleven roles and three scales, plus 198 shaping samples. Those use Mac, Ubuntu and Windows 11 ARM64.

The desktop comparison covers the static GlassText API. Selectable and attributed desktop runs, truncation, system text preference changes, Windows dark appearance, speech, multilingual fallback with the new family and presentation latency remain outside this comparison.

## Replay

The first two commands use NumPy and Pillow. The remaining commands need macOS, Xcode, Docker, the prepared Linux checkout, an unpacked Web distribution and the site's Playwright installation. The typography example also accepts `--widths` to report installed faces in a hidden window.

```sh
python3 scripts/verify-text-parity.py
python3 -m unittest scripts.test_text_parity
work=$(mktemp -d)
GLASS_APPEARANCE=light scripts/compare-linux --library "$work/light"
GLASS_APPEARANCE=dark scripts/compare-linux --library "$work/dark"
node scripts/test-text-parity.mjs /path/to/glassloom-web "$work/web"
python3 scripts/verify-text-parity.py --capture "$work" --web "$work/web"
```
