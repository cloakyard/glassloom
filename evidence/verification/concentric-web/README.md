# Automatic concentric corners in Web windows

[Web integration](../../../ports/web/README.md#inherit-corners-from-a-frame) · [Browser replay](../../../site/scripts/test-glass-shape-masks.mjs) · [Window replay](../../../site/scripts/test-concentric-window.mjs)

On December 30, 2026, we compared `concentricLayer` with [16 SwiftUI layouts](../glass-shape-masks/samples.json) captured on macOS 27.3.1 (26C91) with Xcode 27.3. The [reference](../../../reference/interaction/GlassShapeMasks.swift) uses a rounded container with asymmetric insets, mirrored layouts, minimum radii and seven intermediate geometries. An independent offscreen ImageRenderer run reproduced both PNGs and the sample list byte for byte. No native window or input is needed for the masks. Browser runs use ordinary contrast and transparency, 1× light and 2× dark. The controls receive keyboard focus in the active page.

## What changed

The child now measures its nearest enclosing Web window or marked container. The [earlier comparison](../glass-shape-masks/README.md) supplied the parent rectangle and set four child radii manually. Its scores, striped backdrop responses and input results reproduced exactly with automatic inheritance. The Metal WebGPU and WebGL 2 images matched the saved [1×](../glass-shape-masks/metal-1.png) and [2×](../glass-shape-masks/metal-2.png) PNGs byte for byte.

| Playback | Profiles | Lowest concentric overlap |
| --- | ---: | ---: |
| [M2 Max Metal](apple-gpu.json), Chromium 161 WebGPU and WebGL 2 | 4 | 99.931% |
| [Software rendering](browser.json), Chromium 161 WebGPU and WebGL 2 | 4 | 99.931% |
| [Solid fallback](browser.json), Chromium 161, Firefox 162, WebKit 27.2 | 6 | 99.694% |

The 224 concentric masks form one column of the 672 comparisons. The other two columns are independent ellipse and uneven-corner controls. Each of the 14 profiles checked keyboard focus by accessible name, Space activation, simulated taps and mouse clicks at the center and clipped edges. The full scene checked 196 input actions. On each live surface, moving stripes changed the Clear interior most and Frosted least.

## Motion and lifetime

The [window checks](../../../site/scripts/test-concentric-window.mjs) changed the parent’s size, direction and radii independently, translated the child and inserted a nested container across a shadow slot. Each run reversed a CSS transition while the radius was growing, interrupted its next expansion and checked the final radius and retained focus. The samples record elapsed callback milliseconds, computed frame radius and computed child radius in CSS pixels. With an 8 px inset the largest absolute error across 580 samples was 0.001 CSS px. These measurements describe browser geometry during transitions. They do not measure physical display intervals or SwiftUI’s spring timing.

When a wrapper translated 12 px in Chromium WebGPU, the previous package left the control’s left corners at 29.5233 CSS px. The expected radius was 18 px. All 14 profiles now reached 18 px and retained focus. The largest tracking error during the translation was 0.0286 CSS px, with 382 intermediate samples across the profiles. After five frames detached, the same control moved into another frame’s shadow root. Its radii followed the new frame from 46 to 10 px, then returned to 30 px in the first frame. Changing the abandoned frame caused zero paints.

Each run also checked immediate reduced-motion geometry, replacement with a 120 px minimum clamped to 72 px, and restoration of the original inline corner after removing the layer. A repeating opacity animation triggered zero additional surface paints in six settled animation frames. Changing the retired frame triggered zero paints in four more. The opaque CSS shoulder is circular. Browser window chrome beyond the document, speech and physical touch remain unverified.

## Observer reuse

The [registration replay](../../../site/scripts/test-concentric-observers.mjs) used the solid fallback in Chromium, Firefox and WebKit. It toggled a class 32 times on the same container, waiting two animation callbacks per change. Both builds registered three resize and three mutation observations on the control, wrapper and frame at mount. In each engine, [the original module and current module](observers.json) both updated the control’s radius 32 times between 34 and 30 CSS px. The original repeated 32 resize and 96 mutation registrations. The current module reused the existing observations, with zero additional registrations. These are counts of calls to `observe()`. Rendering speed and memory usage were outside this test.

## Repeat

The extracted 502,272-byte development ZIP contained `glassloom-e46deeb8134aaced`. All 86 checksums passed. All 75 module files matched a separate source build. ZIP SHA-256 was `2b163ab47e6753fdb4ffc2c6ce6ef8f73731066ced18ebce91c66c752950e909`.

The previous package for the registration replay contained `glassloom-72e228b518c2b1e8`. To repeat that comparison, use its module path and append `--baseline` to the observer command.

The offline check compares both reports to the explicit-frame baseline and rejects stale direction, motion, clamping, teardown and idle readings. To repeat live, extract the preview, set `PACKAGE_DIR` to its `glassloom-web` folder and run from the repository root with the project Playwright browsers installed. The last command requires Apple Silicon.

```sh
node site/scripts/test-concentric-window.mjs --check
node site/scripts/test-concentric-observers.mjs "$PACKAGE_DIR"/glassloom-*
out=$(mktemp -d)
node site/scripts/test-glass-shape-masks.mjs "$PACKAGE_DIR"/glassloom-* "$out/browser"
node site/scripts/test-glass-shape-masks.mjs "$PACKAGE_DIR"/glassloom-* "$out/metal" --apple-gpu
```
