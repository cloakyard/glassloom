# Adaptive glass over scrolling content

On December 28, 2026, we tested [the scrolling example](../../../../site/src/luminance/app.mjs) on macOS 27.3.1. These frames show the same Regular control at two scroll positions. Its face, label and icon respond to the artwork underneath. The document keeps its dark appearance throughout.

| Blue hour | Morning light |
| --- | --- |
| ![Dark glass with a white moon and label](dark.webp) | ![Light glass with a black sun and label](light.webp) |

## Repeat the interaction

From the repository root with the site's dependencies and Playwright browsers installed, run the following commands.

```sh
npm --prefix site run test:luminance
npm --prefix site run test:adaptive-material
```

Open `target/Adaptive Glass.html` offline. Scroll or use the arrow to visit all four backgrounds. Turn off **Adaptive glass** while over Morning light to compare with fixed dark glass. Try Clear, Regular and Frosted. The [Web API](../../../../ports/web/README.md#adapt-glass-to-the-backdrop) defaults to off. The example opts in at startup.

The [scroll replay](../../../../site/scripts/test-adaptive-scroll.mjs) used Playwright clicks on the arrow, switch and picker. Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 passed with WebGL 2. The control changed from dark to light to dark to light. Its label, icon and selected tone agreed on every observed animation frame. The test also returned to the first photo with Reduce Motion enabled. A separate Chrome WebGPU run showed the same sequence. These observations cover DOM state and computed colors. They cannot establish exact display timing or physical touch response.

## Contrast on solid backgrounds

The [packaged browser test](../../../../site/scripts/test-adaptive-material.mjs) checks the composited face beside the label against its assigned text color. It ran in headless Chromium with SwiftShader on WebGPU and WebGL 2. Two controls over different colors could choose opposite appearances and swap places without reading the artwork again. Both retained their prior appearance at `#595959` when approached from opposite sides. Disabling adaptation, forced colors, an opaque fallback and removing the backdrop all cleared the automatic styling.

A separate 35-step solid-color sweep on each backend gave these lowest observed ratios at the sample point.

| Material | Backdrop | Contrast |
| --- | --- | --- |
| Clear | `#5a5a5a` | 4.54∶1 |
| Regular | `#006600` | 5.24∶1 |
| Frosted | `#0000ff` | 8.33∶1 |

Glassloom uses an initial relative luminance of 0.101 and switches back across 0.099 or 0.103 to reduce flicker. These thresholds are calibrated for Glassloom. The spot measurements do not guarantee legibility across a photo, a refracting rim or a rapidly moving edge.

## Native coverage

The [Rust API](../../../../docs/integration.md#choose-label-contrast-on-desktop) takes opaque sRGB samples supplied by the app. The model tests cover 10,240 neutral-gray cases across 256 shades, both directions, five strengths, active and inactive windows and two contrast settings. They also exercise menu and pressed-button colors. All 523 tests passed with `cargo test --locked --offline -p glassloom --lib --tests`.

Native renderer pixels, mixed-detail photos, matched scrolling against SwiftUI on iPhone and iPad, and hardware timing remain open. The [Aperture shape comparison](../../aperture/swiftui-27/README.md#matching-the-three-selection-shapes) predates this setting.
