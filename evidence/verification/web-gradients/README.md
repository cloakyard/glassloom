# Linear, radial and angular gradients on the Web

The [packaged Web API](../../../ports/web/drawing.mjs) and the [drawing showcase](../../../site/src/pages/showcase/drawing.astro) produced identical artwork in **288 tiles** across light and dark appearances at 1× and 2×. The [report](results.json) records the package revision, drawing module hash, browser versions, capture hashes and measurements. The comparison covers 12,902,400 pixels after compositing over the background. The SwiftUI comparison below is independent.

## SwiftUI comparison

On December 29, 2026 the [SwiftUI fixture](../../../reference/interaction/GradientReference.swift) ran in a key window on macOS 27.3.1 (26C91), M2 Max, at 2× with standard contrast, motion and transparency. Scripted updates changed the three stops, direction and centers, adjusted opacity, then restored the original artwork. The [shared grader](../../../scripts/check-desktop-gradients.py) checks signed changes from the first frame, absolute RGB errors and complete restoration. Measurements use the 2× sRGB grid. Each 1× pixel covers four reference samples.

Each cell below is the largest mean absolute error for one 160 × 112 pt tile across browsers and appearances, in channel levels from 0 to 255. The last two columns compare the change from the initial frame in the browser with the corresponding change in SwiftUI.

| Geometry | Scale | Opaque | Translucent | Shift change | Opacity change |
| --- | ---: | ---: | ---: | ---: | ---: |
| Horizontal and diagonal | 1× | 1.035 | 3.300 | 1.231 | 3.353 |
| Horizontal and diagonal | 2× | 0.922 | 3.271 | 1.118 | 3.323 |
| Radial and ring | 1× | 1.665 | 2.580 | 1.664 | 2.546 |
| Radial and ring | 2× | 1.362 | 2.486 | 1.156 | 2.413 |
| Full and partial turn | 1× | 1.040 | 3.352 | 1.253 | 3.462 |
| Full and partial turn | 2× | 0.773 | 3.313 | 0.867 | 3.385 |

**Angular seams at 1× remain visible.** The largest single-channel error was 221. At most 105 of 71,680 samples in one tile exceeded 60 levels, within the [existing 0.2% limit](../../../scripts/verify-gradients.py). At most three of these samples per tile fell within 2 pt of the center. All other outliers lay within 0.717 pt of the expected seam. At 2× the peak across all three geometries was 28.

## Input and redraws

Playwright drove headless Chromium 161 with WebGPU on SwiftShader, Firefox 162 with WebGL 2 and WebKit 27.2 with WebGPU on the same Mac. The test rejects opaque fallback. Only the board position and width were pinned to the reference pixel grid.

- **Focus and accessibility.** Tab advanced from Gradients to Color stops. Shift-Tab returned to Gradients. WebKit used Option-Tab. Selecting new stops preserved focus. All three engines exposed one named image with a caption. Chromium's accessibility tree confirmed a single non-focusable image. The tiles have no actions or focus stops. A simulated tap on Restore defaults returned the initial pixels.
- **Glass.** Space enabled the real lens. All three columns changed under glass. The replay checked for leakage outside the lens, changed stops while it was active, then tapped the checkbox off and on. Both the exposed and covered artwork returned exactly. These checks test redraws. The native gradient board has no glass overlay for an optical comparison.
- **Motion.** At 1× the browser started with reduced motion, at 2× with standard motion. Changing this preference preserved the final frame in both directions. The fills have no independent animation. Separate package tests varied the linear endpoints, radial center and angular origin and angle through 33 steps each. Every adjacent frame differed and each reverse step reproduced its earlier pixels. The tests also cover repeated stops, reversed and equal radii, zero sweep and start angles separated by two full turns.

The extra geometry cases test package behavior only. Native interpolation during continuous motion, alternate color spaces, transformed clipping, physical touch, screen reader speech and presentation timing remain open.

## Reproduce

Use the repository's Python measurement environment with Pillow and NumPy, and a Mac with WebGPU and WebGL 2. From the project root, build the site and a separate Web package.

```sh
npm ci --prefix site
site/node_modules/.bin/playwright install chromium firefox webkit
npm --prefix site run build
mkdir -p target
node ports/web/build.mjs target/gradient-package
npm --prefix site run preview -- --host 127.0.0.1 --port 4321
```

In another terminal run the [comparison](../../../site/scripts/test-gradient-parity.mjs). The default reference is the [archived SwiftUI board](../../interaction/gradients). To use a new capture, append the directory printed by `scripts/compare-gradients` as the third argument.

```sh
SITE_URL=http://127.0.0.1:4321 node site/scripts/test-gradient-parity.mjs \
  target/gradient-package/glassloom-* target/gradient-report
```

The command writes 108 PNGs and `results.json` under the report directory. Recheck the [desktop cases](../gradients/README.md) separately.
