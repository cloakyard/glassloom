# Phone Search contrast at rest and under touch

The darkest artwork in light appearance left the selected Guide label at **3.09** contrast. In dark appearance, holding Search or Close on white artwork left the icon at **1.70**. The [compact layout](../../../../../../ports/web/example/explore.html) now keeps a translucent wash under those icons throughout the press. It uses a lighter selection against the light bar, changes the selected ink in each appearance and raises the placeholder opacity.

## Lowest measured contrast

Each cell shows the minimum over Coastline’s landscape, blue `#1A5980`, gray `#777777`, sand `#E6CC99`, plum `#301C45`, black and white. The minima occurred over black in light appearance and white in dark appearance. WebGPU and WebGL 2 agreed on all 308 sampled ink and plate pairs across the two builds.

| Target | Light before | Light revised | Dark before | Dark revised |
| --- | ---: | ---: | ---: | ---: |
| Guide, selected | 3.09 | 4.64 | 3.10 | 5.11 |
| Route and Saved | 4.57 | 4.57 | 4.85 | 6.59 |
| Search | 4.64 | 4.64 | 1.89 | 6.20 |
| Search held | 8.76 | 8.76 | 1.70 | 4.90 |
| Back | 4.70 | 4.70 | 4.58 | 6.10 |
| Back held | 10.10 | 10.10 | 3.50 | 4.39 |
| Find places placeholder | 3.38 | 4.69 | 3.52 | 5.09 |
| Lake, typed | 4.96 | 4.96 | 5.07 | 6.59 |
| Close | 4.70 | 4.70 | 1.87 | 6.10 |
| Close held | 8.76 | 8.76 | 1.70 | 4.90 |

| Renderer | Light | Dark |
| --- | --- | --- |
| WebGPU | [Before](before-light-webgpu.json) · [Revised](release-light-webgpu.json) | [Before](before-dark-webgpu.json) · [Revised](release-dark-webgpu.json) |
| WebGL 2 | [Before](before-light-webgl.json) · [Revised](release-light-webgl.json) | [Before](before-dark-webgl.json) · [Revised](release-dark-webgl.json) |

A repeat with renderer `glassloom-005e5933d579c602` and HTML digest starting `910364edadcc` matched all 154 revised RGB pairs and ratios on each backend.

## What changed visually

The light selection lost some fidelity on the [matched SwiftUI backdrops](../../README.md#search-material-on-a-matched-background). On [blue](wash.json) and [three other backgrounds](other.json), the mean absolute channel difference across 35 patches rose from 5.16 to 5.46 levels out of 255. The largest difference increased from 29 to 35. A first trial with black at 16/255 opacity raised mean error to 5.86. Neutral gray at 57/255 kept more of the original selection contrast on bright backgrounds while preserving readability over black. The [reference captures](../../../search-apple/README.md) use portrait XCTest taps on iOS and iPadOS 27.3 simulators. The Web match uses 402 × 874 at 3× and 820 × 1180 at 2×. It compares patches away from ink.

At tablet widths the same landscape produced byte-identical top strips before and after the CSS change. This separate check covered tabs, selected Search and editing Lake at 820 × 1180 and 1180 × 820 CSS px, both appearances and both renderers. Each strip covered the first 94 CSS px at 2× with the caret hidden.

## Reproduce

On December 28, 2026, Chromium 161.0.8219.4 ran on an Apple M2 Max with macOS 27.3.1. Both packages used `glassloom-fcdf8b319e714007`. The [probe](../../../../../../site/scripts/measure-search-contrast.mjs) checks hardware rendering and records the HTML and JavaScript hashes. At 390 × 844 CSS px and 2× it uses browser touch input to hold Search, release to expand, hold and cancel Back, fill Lake and hold Close. The six flat fixtures replace only the painter in memory.

The ink sample is the median of the 21 brightest pixels in dark appearance or the 21 darkest in light appearance. The plate sample uses a 4 × 8 CSS px band beside each tab label to avoid the curved rim. For icons, the placeholder and the query, it uses a 20 × 2 CSS px band below the ink. The [offline check](../../../../../../scripts/test_search_pair.py) recomputes relative luminance from the saved RGB samples. Revised text must reach 4.5 and icons 3. These samples cover settled states and full pressure. Intermediate frames, other fonts, physical input and screen reader behavior remain open. The results measure the example’s styles separately from the optional adaptive foreground API.

From the repository root with the site dependencies installed, set `GLASSLOOM_WEB_PACKAGE` to the extracted folder. Run the first command alone to recheck archived samples with Python, NumPy and Pillow.

```sh
python3 -m unittest scripts.test_search_pair.SearchPairTests.test_phone_contrast
node site/scripts/measure-search-contrast.mjs "$GLASSLOOM_WEB_PACKAGE" --phone
node site/scripts/measure-search-contrast.mjs "$GLASSLOOM_WEB_PACKAGE" --phone --webgl
node site/scripts/measure-search-contrast.mjs "$GLASSLOOM_WEB_PACKAGE" --phone --light
node site/scripts/measure-search-contrast.mjs "$GLASSLOOM_WEB_PACKAGE" --phone --light --webgl
node site/scripts/measure-search-glass.mjs
node site/scripts/measure-search-glass.mjs --backgrounds
```
