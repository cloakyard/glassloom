# Segmented Picker

On December 28, 2026 we compared the three-option segmented picker against SwiftUI. The browser run used the 0.3 preview. We also regraded the desktop captures below. These checks cover the segmented presentation. Wheel, menu, custom icon and arbitrary-content pickers need separate comparisons.

## Touch and selection on Web

With Reduce Motion enabled, a drag from Near to Far moved the white face under the finger before the binding changed. The iPhone and iPad both kept it on Near, first dimmed Mid and then dimmed Far. Glassloom now leaves the face on Near until release for touches that begin with Reduce Motion enabled. Changing the preference during an existing grip preserves its position. We have no SwiftUI comparison for that setting change.

| Light appearance at 252 pt | SwiftUI | Web after the change |
| --- | --- | --- |
| [iPad held](iPad/standard/held.png), standard motion | 103 pt wide | [102 pt](web/webkit/iPad/standard/held.png) |
| [iPhone in transit](iPhone/standard/mid.png), standard motion | Center at 151.83 pt | [143.67 pt](web/chromium/iPhone/standard/mid.png) |
| [iPad in transit](iPad/reduced/mid.png), Reduce Motion | Near selected, Mid dim | [Near selected, Mid dim](web/firefox/iPad/reduced/mid.png) |
| [iPhone before lift](iPhone/reduced/selection-beforeUp.png), Reduce Motion | Near selected, Far dim | [Near selected, Far dim](web/webkit/iPhone/reduced/dragged.png) |
| [iPhone after release](iPhone/reduced/released.png) | Far selected | [Far selected](web/webkit/iPhone/reduced/released.png), one edit |

The [SwiftUI fixture](../../../reference/interaction/Controls.swift) ran under XCTest on iPhone 17 and iPad A16 simulators with iOS and iPadOS 27.3 (24C64), Xcode 27.3. The [original comparison](../../interaction/apple-27/README.md) records conditions and movie markers. The four input files here are the unmodified third gestures from those recordings. The PNGs preserve the 320 × 78 pt crop at 3× and 2×. In Reduce Motion the original nearest frame to 120 ms before release fell on the release marker itself. We kept that frame and extracted the final earlier presentation from each source movie using [the same crop](../../../scripts/sample-touch.py), at 15.380000 s on iPhone and 14.748333 s on iPad. Those two earlier images serve as the held destination.

[Chromium](web/chromium.json), [Firefox](web/firefox.json) and [WebKit](web/webkit.json) ran headlessly on macOS 27.3.1 (26C91). Each played 239 synthetic touch pointer samples against the real WebGL 2 surface at the original viewport and scale. We mapped the movie intervals between down, first movement and lift onto the corresponding input timestamps. A controlled clock advanced the browser callbacks at 60 Hz and at each comparison. Separate browser keyboard input moved focus to Mid on Left and selected it on Space. Playwright read the named radio group and the single checked radio after each step. [Another 24 interruption runs](../picker/README.md) cover mouse, keyboard, RTL, disabled options and cancellation.

Across 60 frame pairs, the maximum center error outside standard-motion transit was 0.83 pt. During transit the Web face trailed SwiftUI by up to 8.16 pt. Maximum width error was 3 pt. The largest mean absolute RGB error in a 252 × 42 pt control crop was 8.47 levels per channel. The raised edge looks lighter and the dimming of Far is stronger on Web. The grader checks each label separately and limits resting and held center error to 1 pt. It allows one tenth of a segment in transit. The scripted clock does not measure display latency, high refresh rates or physical touch.

## Escape during a drag

On December 28, 2026, [the previous Web build](escape/before.json) (`glassloom-892cd4966abbb091`) cancelled every drag but left the keyboard focus ring hidden after Escape in all 24 touch and pen cases. Document capture consumed the key before the segmented picker could change input mode. Firefox also kept `:focus-visible` off when the focused radio stayed the same. [The revised build](escape/after.json) (`glassloom-e9ee5b5b4b9ae1d3`) hands focus styling back to the keyboard during cancellation. The contact handler still consumes Escape so the enclosing panel stays open.

The [interruption replay](../../../site/scripts/test-picker-interruptions.mjs) ran on macOS 27.3.1 (26C91) in Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 at 390 × 844 CSS px and 2×. Each browser tested light LTR and dark RTL with both motion settings. Chromium routed four emulated touch streams through the browser. The other eight touch streams and all twelve pen streams used synthetic PointerEvents. Playwright delivered mouse and keyboard input.

All 24 revised traces began with a mouse click in an adjacent field and a drag from Near to Far across disabled Mid. No ring appeared during the drag. Escape cleared the pressed label and restored the ring on Near. The late release made no change. The next arrow previewed Far and Space committed it exactly once. Each `touch` and `pen` sample records focus, tab stops, checked index, changes, pressed index and whether the CSS ring was present. The `escaped` flag reports whether the parent received Escape.

In [12 additional WebGL 2 checks](../../../site/scripts/test-picker-parity.mjs), cancellation restored all three DOM labels and the focus ring before lift, including after the raised ink returned. All 60 ordinary interaction crops matched the [previous WebGL replay](web) pixel for pixel. These checks cover computed ring styles, ink state and selection in the browsers. The mixed-input sequence has no paired SwiftUI touch recording. Physical pen, touch and display timing remain open.

The [standalone consumer](../../web/consumer.json) passed in all three browsers. Two preview ZIP builds had SHA-256 `733b2c801c80d3346a881e0a107b6d6285e9b5aa8acef36ac3e8c7f781955894`. All 84 file hashes passed. The extracted picker reproduced the source interruption traces exactly. A second WebGL 2 replay using the ZIP passed all 60 comparisons with unchanged bounds and selection. Of these, 59 RGB crops matched exactly. The Chromium iPhone standard-motion midpoint differed by at most one channel level across 1,011 pixels, averaging 0.0023 levels over the whole crop.

## Desktop

- On macOS [the original 23 stages](../../interaction/picker/results.json) and [the Apple 27 replay](../../interaction/apple-27/ordered-input/controls/picker.json) cover press, drag, reversal, release, outside cancellation, keyboard and AX activation in both appearances. The [27.3.1 disabled-option comparison](../picker-mac/README.md) adds 17 stages per appearance with posted mouse and keyboard events and AXPress. Fifteen comparable phases matched within 1 pt in width and 2 RGB levels. AppKit continued tracking across a posted Escape and committed at lift. Glassloom cancelled. This difference remains intentional.
- The [availability](../../interaction/preferences-availability/README.md) and [focus](../../interaction/preferences-focus/README.md) archives cover 42 and 28 steps in Preferences on each of six configurations. These are historical app observations on Windows Server 2022 at 96 DPI, Linux software Vulkan on X11 and Wayland at 1× and 2× and a macOS 26 runner. SwiftUI 27 supplies the design reference. The [SwiftUI AX values](../forms/swiftui.json) agree on Bell remaining selected during keyboard preview and on Space committing Drop. Client evidence includes Windows UI Automation, macOS AX and AT-SPI. [A separate external Linux click](../../interaction/picker/linux-atspi.json) selected Far.
- The light desktop accent on [Windows](../../interaction/preferences/windows/wide.png) measured 52 × 24 pt and on [Linux](../../interaction/preferences/linux/x11/1/wide.png) 55 × 24 pt against [SwiftUI](../picker-mac/light/swiftui/unavailable.png) at 53 × 24 pt. The grader counts sustained blue columns, excluding isolated colored text pixels. With the middle option disabled, pressing the third option darkened its face while leaving the first selected. The relative RGB darkening differed from SwiftUI by at most 0.76 percentage point per channel. Comparing the relative change accounts for the different backdrops. Escape restored the resting face and a late release made no edit.

Desktop measurements sample states, not frame pacing. Windows and Linux dark grouped faces, fresh ARM VM runs, physical keys and spoken feedback remain open. Orca on Wayland reported selection on focus return rather than immediately on Space.

## Repeat

Run these checks from the repository root with Pillow, NumPy and the site's Playwright browsers installed. The first two use saved evidence. Set `GLASSLOOM_WEB_PACKAGE` to the extracted `glassloom-web` directory for a new browser run.

```sh
python3 scripts/verify-picker-parity.py
python3 -m unittest discover -s scripts -p test_picker_parity.py
out=$(mktemp -d)
node site/scripts/test-picker-parity.mjs "$out"
python3 scripts/verify-picker-parity.py --web "$out"
node site/scripts/test-picker-interruptions.mjs "$GLASSLOOM_WEB_PACKAGE"/glassloom-* > "$out/interruptions.json"
```
