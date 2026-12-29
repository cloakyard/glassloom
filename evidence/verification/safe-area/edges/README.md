# How an edge changes as rows pass behind a pinned bar

A short scroll reveals the difference between a moving fade and a fixed fade. With a 44 pt pinned bar, scroll the first row up by 8 pt. In [SwiftUI](../../../../reference/interaction/EdgeProfile.swift) the row reaches an already visible fade that continues about 10 pt beyond the bar. The earlier Web treatment dimmed the entire effect during the first 44 pt of travel. It also faded the sides of a horizontal row where the native study showed no side effect.

The [Web layer](../../../../ports/web/surface.mjs) now accepts `profile: () => ({safeArea: true, style: "soft"})`. The [pinned bar showcase](../../../../site/src/pages/showcase/scroll-bars.astro) uses it. Set `style` to `"hard"` for a distinct boundary or `"hidden"` to remove the effect. The default tint uses white in light appearance and #1e1e1e in dark. Supply `background` as a six-digit hex color to match a different solid canvas fill. The existing profile without `safeArea` retains its depth response and horizontal fades.

- The soft transition starts at 85% backing color for the default strength. Its gradient follows the bar height and extends 10 local pixels into the viewport. It turns off at the resting edge.
- The hard transition downsamples each strip to a small tile, scales it back up beneath the same tint and draws a one-device-pixel separator on the content side. The two bars reuse separate tiles to avoid switching sizes. The backing pixels are cleared after every use. The blur is an approximation.
- The horizontal safe-area strip leaves content visible under the buttons. Reduce Transparency suppresses both treatments. An explicit opaque override remains available.

## What was measured

On December 29, 2026 the native study ran in 704 × 320 pt key windows at 2× on an Apple M2 Max with macOS 27.3.1 (26C91) and Xcode 27.3. SwiftUI used standard motion, transparency and contrast. An AppKit mouse sequence clicked all eight glass buttons at the beginning, middle and end of each style. The [light window](swiftui/ltr.json) reads left to right and the [dark window](swiftui/rtl.json) reads right to left.

The [browser comparison](../../../../site/scripts/test-edge-profile.mjs) ran Chromium 161, Firefox 162 and WebKit 27.2 at the same size and scale. It checked 324 paired frames across two styles and two appearances. Each frame includes one uniform strip, two multicolor strips with opposing 56 and 72 pt insets and a horizontal strip. Scroll positions advance from the top, reverse and approach the opposite edge. The browser uses the native content positions and verifies that the real scroll viewport, row layer and buttons reach those locations. The comparison isolates the layer before refraction and reads the same pixels with the live renderer flag on and off.

| Mean absolute RGB error out of 255 | [Earlier fallback](before.json) | [Safe area](after.json) | Largest remaining channel error |
| --- | ---: | ---: | ---: |
| Soft, uniform | 18.331 | 0.438 | 3 |
| Soft, colored bands | 8.726 | 1.107 | 10 |
| Soft, horizontal | 31.816 | 0.223 | 1 |
| Hard, uniform | 9.926 | 0.615 | 16 |
| Hard, colored bands | 6.613 | 1.164 | 17 |
| Hard, horizontal | 71.819 | 0.223 | 1 |

The 321,408 compared pixels include both bar regions plus 8 pt of adjacent content on a line 12 pt from the side, away from the buttons. The means average six browser and appearance combinations. The earlier controller at `07f337315` used separate hard paths for the live shader and the fallback. The earlier column measures only the fallback. The largest residuals occur near transitions. The check caps each browser's mean at 2 levels for vertical edges and 1 for horizontal edges. See the full [light soft](swiftui/ltr-14.png), [light hard](swiftui/ltr-41.png), [dark soft](swiftui/rtl-14.png) and [dark hard](swiftui/rtl-41.png) frames. The [light](swiftui/ltr.png) and [dark](swiftui/rtl.png) scanline archives store four rows per native capture, in pane order.

All 96 repeated browser poses reproduced their pixels exactly. All 288 mouse clicks and emulated taps reached their named buttons. Tab and Return activated all 48 keyboard targets. The dark browser replay requested reduced motion. There is no timed animation in these profile comparisons.

The [full showcase replay](showcase.json) covered another 186 states, 72 keyboard steps, focus return, inspector alignment and cancelled drags. Chromium used software WebGPU in light mode, including a change to Reduce Transparency and back. All remaining runs exercised the opaque fallback. The Web grader now predicts the fade on exposed rows near a bar while keeping the prior three-level tolerance. Earlier desktop and safe-area layout checks still passed.

This measures settled scroll positions and reversals. Continuous physical inertia, touch latency, arbitrary textures, screen reader speech and individual glass-button optics remain outside this comparison. The earlier [layout study](../README.md) still records the surprising result of requesting hidden edges with its modifier order. These measurements do not assume that a hidden SwiftUI sample is a bare background.

## Reproduce

With the site dependencies and Playwright browsers installed, run the first command against the saved strips. Optionally pass an extracted module directory containing `surface.mjs`. To repeat the native capture, keep the Mac active for both windows and supply unused output directories.

```sh
node site/scripts/test-edge-profile.mjs
scripts/capture-edge-profile target/edge-native
node site/scripts/test-edge-profile.mjs --pack target/edge-native target/edge-strips
node site/scripts/test-edge-profile.mjs ports/web target/edge-strips
python3 scripts/verify-scroll-bars.py
```

For an earlier module directory append `--baseline` to measure the old fallback. With a built site running on the local preview server, run `SITE_URL=http://127.0.0.1:4321 node site/scripts/test-scroll-parity.mjs target/edge-showcase.json`.
