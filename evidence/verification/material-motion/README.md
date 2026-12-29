# Small text while the backdrop moves

All **2,560 protected labels** passed 4.5∶1 in 256 distinct Web screenshots. The lowest contrast on live glass was **4.63∶1** for secondary text. All five materials kept responding to the artwork after restoring full transparency and standard contrast.

The [packaged Web module](../../performance/control-usage/README.md#web) was `glassloom-0739c9e97c467abf`. On December 30, 2026, Playwright drove Chromium 161.0.8219.4 on macOS 27.3.1 (26C91) at 2×. Both WebGPU and WebGL 2 used SwiftShader. Chromium emulated the color scheme, contrast and transparency media features through the DevTools protocol. No physical touch input or macOS preference changes were involved.

## What changed on screen

A 15 px title and 13 px subtitle stay fixed over an animated crop of each of [four photographs](../../../reference/groups/) and a moving black-and-white boundary. The study uses the package's standard material layers, label colors and per-layer `protectText` option. An animation-frame callback invalidates the surface throughout the run, including while preferences change. Each backend visits the following sequence in light and then dark appearance.

1. Pan across the coffee photograph and slide the boundary behind the letters.
2. Raise contrast on the camera photograph, then restore it.
3. Reduce transparency on the rocket photograph, then restore it.
4. Enable both preferences on the cat photograph, then restore both.

| Mode | Screenshots | Labels | Minimum primary | Minimum secondary |
| --- | ---: | ---: | ---: | ---: |
| Live | 160 | 1,600 | 4.914∶1 | 4.630∶1 |
| Increased contrast | 32 | 320 | 13.890∶1 | 7.932∶1 |
| Reduced transparency | 32 | 320 | 7.354∶1 | 4.582∶1 |
| Both preferences | 32 | 320 | 13.890∶1 | 7.932∶1 |

All 906 WebGPU and 1,054 WebGL 2 surface callbacks between the first and last captures reported the requested live or opaque path across 26 preference changes. Each eight-screenshot group reached at least four distinct crop positions. The [verifier](../../../scripts/verify-material-motion.py) rejects a frozen live plate, variation in a solid or increased-contrast plate, duplicate screenshots, lost text hierarchy and any fully covered pixel below 4.5∶1.

## How a sample works

A second canvas copies the artwork and the live rendering canvas in the same surface callback. It appears upside down below the labels. For a solid fallback, the lower plate inherits the corresponding CSS background directly. This avoids pausing the animation or running two independent renderers. A 16-bit counter painted into the artwork outside the material links both halves of each screenshot to one [draw record](capture.json). The packer checks the counters and all 8,169 uncovered pixels in each label crop for exact agreement before storing any sample.

[Opposite masks](masks.png) identify 763 fully covered title pixels and 360 subtitle pixels. The [sample atlas](samples.png) stores five rows of RGB ink samples followed by their five matching background rows per screenshot. Each row ends with the two 80-pixel registration borders. The [results](results.json) include all 1,437,440 measured ink and backdrop pairs.

The screenshots sample ongoing motion. The copy and screenshot operations can affect scheduling. This test cannot establish physical presentation timing, contrast in unsampled frames, antialiased text edges, OS preference delivery, mobile GPU behavior or SwiftUI optical parity. See the [separate SwiftUI chart comparison](../material-balance/README.md) for calibrated face error.

## Repeat

Regrade the archive from the repository root.

```sh
python3 scripts/verify-material-motion.py
python3 scripts/test_material_motion.py
```

For a fresh run with Playwright Chromium installed, set `GLASSLOOM_WEB_PACKAGE` to the extracted `glassloom-web` directory. The [capture script](../../../site/scripts/test-material-motion.mjs) uses the local module and repository photographs.

```sh
node site/scripts/test-material-motion.mjs target/material-motion
python3 scripts/verify-material-motion.py --pack target/material-motion --folder target/material-motion-graded
```
