# Reusing a Canvas symbol without darkening its overlap

Two overlapping shapes should take on opacity and blend with the surface together. Painting each shape with the same opacity leaves a second color mix inside the overlap. The [Web drawing layer](../../../ports/web/canvas.mjs) now accepts `layer.symbol(emblem, x, y, options)`. The emblem paints into its own raster once. Each placement composites that raster with its own transform, clip, opacity and blend mode.

[Earlier per-shape rendering](before.json) · [Grouped rendering](after.json) · [SwiftUI captures](swiftui/input.json) · [Timing samples](benchmark.json)

## SwiftUI comparison

On December 29, 2026 the [reference](../../../reference/interaction/CanvasSymbols.swift) used SwiftUI Canvas, a tagged symbol and GraphicsContext.drawLayer in an offscreen ImageRenderer. The host was an Apple M2 Max running macOS 27.3.1 (26C91) with Xcode 27.3. Increase Contrast, Reduce Motion and Reduce Transparency were off. No key window or physical input was involved in the native captures. An initial probe that drew the symbol directly produced identical images in all four modes. Wrapping each symbol in drawLayer made the four native blends distinct.

The 200 × 144 pt scene contains five placements clipped to an ellipse. Three positions exercise translation, rotation, reflection, shear, overlap and immediate reversal. Normal, multiply, screen and difference use 75% opacity. The 48 reference images cover both mirrored and original placement at light 1× and dark 2×. [Chromium, Firefox and WebKit](../../../site/scripts/test-canvas-symbols.mjs) render the same scene in a browser canvas. The dark browser run requests reduced motion. Each pose is selected directly, with no timed animation.

| Check | Earlier Web primitives | Reusable symbols |
| --- | ---: | ---: |
| Mean of 144 frame errors, RGB levels out of 255 | 3.024 | 0.025 |
| Worst single frame mean | 9.336 | 0.076 |
| Largest channel difference at any pixel | 191 | 46 |
| Flat native pixels differing by more than 3 levels, out of 9,626,574 | 872,966 | 0 |
| Full scene draws across 12 mounts and 240 explicit redraws | 264 | 252 |
| Calls to draw the two-part emblem | 1,320 | 12 |

The [earlier build](before.json) at `0c7fda42b` used the public primitive API and per-operation opacity. It had no reusable isolated symbol. The revised build used `6a1debf5a`. The full image mean includes every pixel. The flat-area check independently identifies native pixels whose 3 × 3 neighborhood stays within one channel level of the center. Differences at clipped and sheared edges remain. All 96 return frames were byte-identical to their earlier browser poses.

## Input and lifetime

- All 108,000 browser hit queries matched classifications from SwiftUI paths in reverse paint order. These include repeated checks of 2,700 distinct points and placements. Each symbol uses a local hit path constrained to its own bounds and the enclosing clip.
- In 144 routed mouse clicks and emulated taps, the output named the selected symbol or reported an outside hit. Each canvas had a name and five companion HTML buttons. All 60 keyboard activations by Tab traversal and Return selected the matching emblem. The test probes the browser's Tab binding, including Option-Tab on macOS WebKit.
- In every browser at each scale and direction, the cache retained a symbol across repeated placements, explicit redraws and a hide/show cycle. Changing the version, replacing the painter or changing raster size rebuilt it. Invalid opacity, unknown blend modes, empty dimensions and a throwing painter were rejected. A transparent stamp created no hit target. Teardown removed all hit regions.
- The [previous contour and stroke replay](../shape-parity/README.md) also produced an unchanged report.

## Redraw cost

The [timing replay](../../../site/scripts/bench-canvas-symbols.mjs) drew 50 identical 48 × 48 waveform thumbnails on a 480 × 240 canvas. Each thumbnail contains 22 bars. Both routes used the same current renderer. Ten frames warmed each route. Nine pairs of 20-frame batches alternated which route ran first. Every draw included a one-pixel readback with `willReadFrequently` enabled. The final warm and measured PNGs agreed exactly. Each measured batch made 1,000 direct waveform calls or reused the same cached image without another waveform call.

| Browser | Scale | Direct median for 20 frames | Cached median for 20 frames |
| --- | --- | ---: | ---: |
| Chromium 161 | 1× | 6.8 ms | 2.1 ms |
| Chromium 161 | 2× | 8.9 ms | 4.7 ms |
| Firefox 162 | 1× | 6 ms | 1 ms |
| Firefox 162 | 2× | 7 ms | 4 ms |
| WebKit 27.2 | 1× | 8 ms | 3 ms |
| WebKit 27.2 | 2× | 13 ms | 4 ms |

These timings include script, browser drawing and readback on a shared machine. They exclude physical presentation, use coarse timers on some engines and apply only to repeated content. Changing every symbol on each frame requires new rasters. A live descriptor retains one raster per mounted scene. A changing palette or model must update the descriptor's version before redraw.

Unverified areas include wide-gamut and HDR blending, arbitrary filters, fractional display transfers, native screen reader speech, physical pen and touch input, and end-to-end frame timing.

## Reproduce

Install the site dependencies and Playwright browsers. Use a new destination for fresh SwiftUI captures. The browser replay also accepts an extracted module directory containing `canvas.mjs`.

```sh
node site/scripts/test-canvas-symbols.mjs
node site/scripts/bench-canvas-symbols.mjs
scripts/capture-canvas-symbols target/canvas-reference
node site/scripts/test-canvas-symbols.mjs ports/web target/canvas-reference
mkdir -p target/earlier-canvas
git show 0c7fda42b:ports/web/canvas.mjs > target/earlier-canvas/canvas.mjs
node site/scripts/test-canvas-symbols.mjs target/earlier-canvas --baseline
```
