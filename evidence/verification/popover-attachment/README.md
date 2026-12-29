# Web popover attachment

An anchored popover previously left an empty 13 px gap between the panel and its button. The panel also read layout on every animation frame while idle. [The controller](../../../ports/web/popover.mjs) now uses one arrow profile for all four directions and follows the button and boundary through layout notifications. The rounded arrow is painted on the dialog’s backdrop so scrolling content cannot clip it. Outside taps still reach the full backdrop.

## Results

[Replay](../../../site/scripts/test-popover-attachment.mjs) on December 29, 2026, on macOS 27.3.1 (26C91), Apple silicon. Headless Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 ran in both appearances. The test uses the exported popover, Glassloom buttons and the package stylesheet.

| Measurement | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| SwiftUI content rectangles matched | 30/30 | 30/30 |
| Layout reads per idle 16-frame interval, all six runs | 48 | 0 |
| Touch openings with an attached reveal | 0/12 | 12/12 |
| Mean absolute width error, dark, pt | 15.09 | 0.82 |
| Mean absolute RGB error, dark, out of 255 | 16.50 | 2.88 |
| Mean absolute RGB error, light, out of 255 | 13.17 | 6.75 |

**Placement and cost.** The [SwiftUI palette](../../../reference/interaction/PalettePopover.swift) used macOS 26.7.3 (25G342), Reduce Transparency and programmatic presentation at 1×. The mouse replay used the recorded [light](../../interaction/palette/swiftui/light/frames.json) and [dark](../../interaction/palette/swiftui/dark/frames.json) 760 × 540 pt windows with the same 88 × 36 button and 264 × 216 panel. Tests compare all four sides and a moved anchor, and check paint on the attachment axis in dark mode. Additional cases cover RTL, flipping, corner clipping, an independently translated boundary, a centered fallback at 200% text size, a hidden trigger, adaptive placement and arrow opt-out.

The idle probe counts calls to `getBoundingClientRect()` on the dialog, button and boundary after placement settles. It measures work removed from the main thread. It does not measure frame time, energy or speed relative to SwiftUI.

**Shape and paint.** The [SwiftUI detail popover](../../../reference/catalog/GesturePage.swift) was [opened by XCTest](../../../reference/catalog/CatalogTests.swift) on iPhone 17 and iPad A16 simulators running iOS and iPadOS 27.3 (24C64). The [recordings](../button-ownership/README.md) supply the native PNGs. Playwright uses a 402 × 874 viewport at 3× and 820 × 1180 at 2× with emulated touch. The 108 × 68 CSS px panel appears above a button on a plain white or black background.

| Example | Native | Chromium | Firefox | WebKit |
| --- | --- | --- | --- | --- |
| Phone, dark | [SwiftUI](<../button-ownership/iPhone/dark/testDialogs Detail popover.png>) | [Web](frames/chromium-iPhone-dark.png) | [Web](frames/firefox-iPhone-dark.png) | [Web](frames/webkit-iPhone-dark.png) |
| Tablet, light | [SwiftUI](<../button-ownership/iPad/light/testDialogs Detail popover.png>) | [Web](frames/chromium-iPad-light.png) | [Web](frames/firefox-iPad-light.png) | [Web](frames/webkit-iPad-light.png) |

Both images are decoded in the same engine. A 40 × 13 pt strip spans the gap at the center of each button. Its top row in the native PNG is 1540 on the phone and 1317 on the tablet, measured in device pixels. The Web crop starts at 92 CSS px. RGB errors include the rim and cast shadow. On black, the replay counts pixels with red above 20 at depths 1 through 11 pt, divides each count by the display scale and compares those widths. White-on-white rendering lacks that contrast, so the light measurement uses RGB only. Each mean covers six viewport and engine combinations per appearance. The replay rejects any profile with RGB error at or above 10 or dark width error at or above 1.5 pt.

**Motion and input.** The replay pauses the shared 400 ms reveal at 0, 50, 100, 200 and 360 ms. It checks scale, opacity and the gap from the panel to the button. It interrupts at 80 ms, reopens immediately, changes panel width during a new reveal and enables Reduce Motion while it is running. It then checks a reduced-motion touch and switches to mouse in the same session. The dialog must consume outside taps, wrap Tab, return focus on Escape and expose its state to the opener. Chromium additionally checks the accessibility tree, a held backdrop drag that returns to its starting point and contact cancellation. The [focus handoff suite](../modal-handoff/README.md) separately covers disabled and inert triggers and native form closure.

**Tint studio integration.** A second [replay](../../../site/scripts/test-palette.mjs) passed all 240 combinations of 40 states, two appearances and three engines. The isolated page reused the [studio](../../../site/src/pages/showcase/palette.astro) HTML and page script with the extracted preview’s controller exports, shader loader and stylesheet. Chromium used WebGPU through SwiftShader. Firefox and WebKit used opaque fallback. Anchor positions, focus, tint, commit and rollback results matched the [archived measurements](../../web/palette.json). Only the Chromium and Firefox version labels differed.

**Scope.** The strip measures one settled arrow over uniform backgrounds. Its sample excludes text, button and panel body. The light shadow remains visible and the dark shoulders remain slightly narrow. Other orientations have placement and paint checks only. The animation samples test the Web curve and attachment. A time-matched native motion capture, underlying live image refraction, physical finger and trackpad interaction, assistive technology and display latency remain unverified.

## Reproduce

Use the repository’s Web test environment with all three Playwright engines. From the repository root, pass an extracted package directory containing the single `glassloom-*` module or build one locally.

```sh
work=$(mktemp -d)
node ports/web/build.mjs "$work/after"
node site/scripts/test-popover-attachment.mjs "$work/after" --frames "$work/frames" > "$work/after.jsonl"
node site/scripts/test-modal-handoff.mjs "$work/after" > "$work/focus.jsonl"

mkdir "$work/source"
git archive fee3d4d77 ports/web shaders/glass.wgsl LICENSE crates/glassloom/src/calibration.rs | tar -x -C "$work/source"
node "$work/source/ports/web/build.mjs" "$work/before"
node site/scripts/test-popover-attachment.mjs "$work/before" --baseline > "$work/before.jsonl"
```

The baseline directory contains `glassloom-6f0ab540f1976755`. The extracted 0.3 preview `Glassloom-Web-dev-39c4be032143.zip` contains `glassloom-68be0c32cde1475e`. Its results matched the local build byte for byte. The baseline option records the prior missing arrow, motion and idle cost without applying the new thresholds.
