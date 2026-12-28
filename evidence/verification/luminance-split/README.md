# One label across a black and white boundary

A control can choose an appropriate glass tone and still lose part of a word. On December 28, 2026, we rendered the same word **Contrast** once on each capsule. A vertical boundary passed through that single text span at its center and 8 CSS pixels to either side. Each position ran black to white and white to black. The first two rows of each image are solid controls. Columns show Clear, Regular and Frosted.

| Global adaptive material | With adaptive foreground on the label |
| --- | --- |
| ![Body tone only](webgpu-light-body.png) | ![Body and label](webgpu-light-combined.png) |

The [capture](capture.json) used the extracted `glassloom-29f29d2cd2b30d44` module in headless Chromium 161.0.8219.4 on macOS 27.3.1. WebGPU and WebGL 2 used software rendering with SwiftShader. The fixture used 160 × 48 CSS pixel capsules at 2× and a 17 px semibold system font in light and dark appearances. These are static, settled measurements of the opt-in policies.

| Split field | Labels below 4.5∶1 with inherited ink | Minimum with inherited ink | Labels with local backing | Minimum with adaptive foreground |
| --- | ---: | ---: | ---: | ---: |
| Clear | 24 of 24 | 1.2889 | 24 | 21 |
| Regular | 24 of 24 | 3.9405 | 24 | 21 |
| Frosted | 0 of 24 | 10.1282 | 0 | 10.1282 |

[All 24 solid controls](results.json) reached at least 14.5482∶1 with either setting. Of 79,344 fully covered text pixels over split backgrounds, 23,244 fell below 4.5∶1 with inherited ink and zero with adaptive foreground. Foreground measurement left the plate tone and label geometry unchanged. Disabling that option restored each original screenshot.

## What to enable

Use the [same package](../../../ports/web/README.md#adapt-glass-to-the-backdrop) for the stylesheet and module. The example assumes the extracted module directory is named `glassloom`, and the host supplies the two canvases and its own `paintBackdrop` function.

```html
<link rel="stylesheet" href="./glassloom/layout.css">
<div id="plate"><span class="gl-legible">Contrast</span></div>
```

```js
import {loadShader, mountSurface, setAdaptiveMaterial, shapeLayer} from "./glassloom/index.mjs"

const plate = document.querySelector("#plate")
const label = plate.querySelector(".gl-legible")
setAdaptiveMaterial(true)
const surface = mountSurface({
  art, canvas, shader: loadShader, paintBackdrop,
  layers: [shapeLayer(plate, () => ({strength: 0.5}))]
})
surface.setLayout({adaptiveForeground: [label]})
```

For an existing surface, keep the document preference and pass the full list of protected labels to `setLayout`. Supply `adaptiveForeground: false` to remove foreground protection while leaving the adaptive material enabled.

[Adaptive material](../../../ports/web/luminance.mjs) samples the source artwork to choose one plate tone. The label inherits an ink color. [Adaptive foreground](../../../ports/web/foreground.mjs) inspects the finished glass under the supplied label and can request a solid backing behind just that text. The test observed one completed foreground transfer for all 24 labels on each surface. The word remains one color. This does not provide per-glyph inversion or a guarantee during motion. Passing `true` for the whole panel and supplying a specific text span have [different coverage](../../interaction/luminance/web/README.md).

## Measurement and replay

The [grader](../../../scripts/verify-luminance-split.py) intersects white-on-black and black-on-white masks to exclude partially covered antialiased edges. It checks that fully covered letters lie on both sides of each boundary. At each such pixel, it measures the actual foreground relative to the same scene with the inner text hidden and any backing retained. The outer quarters of each cell must stay unchanged. This test does not measure GPU hardware, speech, frame latency, arbitrary fonts, moving backdrops or SwiftUI visual agreement.

```sh
python3 scripts/verify-luminance-split.py --check-recorded
export GLASSLOOM_WEB_PACKAGE="$PWD/target/glassloom-web"
node site/scripts/test-luminance-split.mjs target/luminance-split
python3 scripts/verify-luminance-split.py target/luminance-split
```
