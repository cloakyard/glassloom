# Small text while the backdrop moves

All **5,120 protected labels** passed 4.5∶1 in 512 Web screenshots across software and hardware runs. The lowest contrast on live glass was **4.63∶1** for secondary text. All five materials kept responding to the artwork after restoring full transparency and standard contrast.

The [packaged Web module](../../performance/control-usage/README.md#web) was `glassloom-fc25c195e95b2a86`. On December 30, 2026, Playwright drove Chromium 161.0.8219.4 on macOS 27.3.1 (26C91) at 2×. Both WebGPU and WebGL 2 ran on SwiftShader and again on the physical Apple M2 Max. The [hardware record](apple/capture.json) identifies the non-fallback Apple device configured on the WebGPU canvas and the ANGLE Metal renderer on the WebGL 2 canvas. Chromium emulated the color scheme, contrast and transparency media features through the DevTools protocol. No physical touch input or macOS preference changes were involved.

The [Metal](metal/README.md), [Ubuntu ARM64](linux/README.md) and [Windows ARM64](windows/README.md) replays each checked the same five materials across 128 frames. All 3,840 native labels cleared 4.5∶1. With the two Web runs, that gives **8,960 passing labels**. These counts measure contrast during a sequence of frames. Display timing and live system preference changes need separate tests.

[Held Web replacements](../material-preferences/replacement/README.md) and [live Windows theme changes](../material-preferences/windows/README.md) check appearance updates independently of contrast. The [wider blur experiment](../material-twelve/README.md) still misses the fine stripe and 2× performance targets.

The [individual stripe comparison](../material-bars/README.md) checks local contrast and both ends of a color transition. The [moving background replay](../material-oblique/README.md) covers diagonal stripes and three photographs. All 132 WebGPU and WebGL 2 sequences matched across the sampled regions.

## What changed on screen

A 15 px title and 13 px subtitle stay fixed over an animated crop of each of [four photographs](../../../reference/groups/) and a moving black-and-white boundary. The study uses the package's standard material layers, label colors and per-layer `protectText` option. An animation-frame callback invalidates the surface throughout the run, including while preferences change. Each backend visits the following sequence in light and then dark appearance.

1. Pan across the coffee photograph and slide the boundary behind the letters.
2. Raise contrast on the camera photograph, then restore it.
3. Reduce transparency on the rocket photograph, then restore it.
4. Enable both preferences on the cat photograph, then restore both.

The counts below are per run. The [M2 Max results](apple/results.json) and [software results](results.json) had identical minima to four decimal places for each role and setting. Timing and sampled positions differed.

| Mode | Screenshots | Labels | Minimum primary | Minimum secondary |
| --- | ---: | ---: | ---: | ---: |
| Live | 160 | 1,600 | 4.914∶1 | 4.630∶1 |
| Increased contrast | 32 | 320 | 13.890∶1 | 7.932∶1 |
| Reduced transparency | 32 | 320 | 7.354∶1 | 4.582∶1 |
| Both preferences | 32 | 320 | 13.890∶1 | 7.932∶1 |

Between the first and last captures the M2 Max reported 608 WebGPU and 840 WebGL 2 callbacks. SwiftShader reported 931 and 1,150 respectively. Both captures ran alongside other validation jobs. These totals describe the sampled interval and cannot be compared as frame rates. Every callback used the requested live or opaque path across 26 preference changes per run. Each eight-screenshot group reached at least four distinct crop positions. The [verifier](../../../scripts/verify-material-motion.py) rejects a frozen live plate, variation in a solid or increased-contrast plate, duplicate screenshots, lost text hierarchy and any fully covered pixel below 4.5∶1.

## Sampling the boundary

The first hardware trial captured the boundary at x = 145–160 px while the measured area occupied x = 48–112 px. The test rejected those unchanged backgrounds. The boundary now moves between 50 and 110 px over a 41-frame cycle. A 30-frame cycle had produced only three sampled positions on one software run. Both archives pass the same motion, registration and contrast checks.

## How a sample works

A second canvas copies the artwork and the live rendering canvas in the same surface callback. It appears upside down below the labels. For a solid fallback, the lower plate inherits the corresponding CSS background directly. This avoids pausing the animation or running two independent renderers. A 16-bit counter painted into the artwork outside the material links both halves of each screenshot to one [draw record](capture.json). The packer checks the counters and all 8,169 uncovered pixels in each label crop for exact agreement before storing any sample.

[Opposite masks](masks.png) identify 763 fully covered title pixels and 360 subtitle pixels. The [sample atlas](samples.png) stores five rows of RGB ink samples followed by their five matching background rows per screenshot. Each row ends with the two 80-pixel registration borders. Each run measures 1,437,440 ink and backdrop pairs. The [hardware masks](apple/masks.png) and [hardware samples](apple/samples.png) use the same layout.

The screenshots sample ongoing motion. The copy and screenshot operations can affect scheduling. This test cannot establish physical presentation timing, contrast in unsampled frames, antialiased text edges, OS preference delivery, mobile GPU behavior or SwiftUI optical parity. See the [separate SwiftUI chart comparison](../material-balance/README.md) for calibrated face error.

## Repeat

Regrade the archive from the repository root.

```sh
python3 scripts/verify-material-motion.py
python3 scripts/verify-material-motion.py --apple-gpu
python3 scripts/verify-material-motion.py --metal
python3 scripts/verify-material-motion.py --linux
python3 scripts/verify-material-motion.py --windows
python3 scripts/test_material_motion.py
```

For a fresh run with Playwright Chromium installed, set `GLASSLOOM_WEB_PACKAGE` to the extracted `glassloom-web` directory. The [capture script](../../../site/scripts/test-material-motion.mjs) uses the local module and repository photographs.

```sh
node site/scripts/test-material-motion.mjs target/material-motion
python3 scripts/verify-material-motion.py --pack target/material-motion --folder target/material-motion-graded
```

On an Apple silicon Mac, verify the hardware adapter in both the capture and the grading step.

```sh
node site/scripts/test-material-motion.mjs target/material-apple --apple-gpu
python3 scripts/verify-material-motion.py --pack target/material-apple --folder target/material-apple-graded --apple-gpu
```
