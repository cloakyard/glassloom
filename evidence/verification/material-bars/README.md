# Individual stripe responses on five materials

The [shipping finish](../material-finish/README.md) reduced error on **336 of 840 individual stripe samples** compared with the [preceding finish](../material-contrast/README.md). The other 504 tied. The largest remaining differences from SwiftUI occur on thin materials. On the light Mac chart, Ultra Thin retains a 23.75-level difference between nearby black and white bars. The corresponding SwiftUI samples differ by less than half a level.

A separate test of the [deeper WebGPU filter](../material-deep/README.md) found a problem hidden by its averages. On light Ultra Thick with the colors swapped, it broadened the 1× transition to **136.58 pt**. SwiftUI measured **67.87 pt**. The new error was 17.61 pt larger than the shipping filter’s error. At 2× the same transition widened to 136.64 pt. Check the two ends of this transition independently before increasing the blur radius.

## How to read the chart

The [reference](../../../reference/interaction/MaterialReference.swift) reverses 8 pt bars and exchanges adjacent background colors. Each 608 × 80 pt plate has a primary and secondary label on the left. The stripe measurement uses a 64 × 16 pt interior patch well clear of text and rims.

For each of six bar centers from x = 548 to 588 pt, the [grader](verify.py) averages RGB values over the central 4 pt, then subtracts the mean of the two neighboring cores 8 pt away. This removes a linear background slope. The outer two bars provide the neighbors. Positive response means the underlying white is brighter than black, including after reversal. The [results](results.json) keep each position and each thickness separate. The table averages both arrangements in light appearance. Values use the 0–255 sRGB code scale.

| Surface | Ultra Thin | Thin | Regular | Thick | Ultra Thick |
| --- | ---: | ---: | ---: | ---: | ---: |
| Metal 2× | 23.75 | 16.75 | 9 | 1.25 | 0 |
| Ubuntu Vulkan 1× | 24 | 17 | 9 | 0.50 | 0 |
| Windows D3D11 1× | 24 | 17 | 9 | 0.50 | 0 |
| Chromium WebGPU and WebGL 2 at 2× | 23.50 | 16.75 | 9 | 1.25 | 0 |
| Firefox WebGL 2 and WebKit WebGPU at 2× | 23.75 | 16.75 | 9 | 1.25 | 0 |

The comparison with the preceding finish uses 28 paired charts. Each covers five thicknesses and six bar centers. [Firefox and WebKit](../material-finish/live/README.md) add 16 charts without matching earlier live captures. The largest absolute SwiftUI response across both appearances and arrangements is 0.423. Two reversed layouts can reveal a sign error, but cannot establish what happened between them.

## Where the color transition lands

The existing 10–90% width test uses two four-point strips across the navy and cream boundary at x = 160 pt. We also keep each crossing and its 50% midpoint relative to that boundary. A wider transition can move the whole curve in the wrong direction. Lower absolute error means closer agreement with SwiftUI.

| Shipping change | Improved | Tied | Worsened | Largest increase in error |
| --- | ---: | ---: | ---: | ---: |
| Local bar response | 336 | 504 | 0 | 0 |
| 10–90% width | 84 | 56 | 0 | 0 |
| 10% position | 70 | 66 | 4 | 0.017 pt |
| Midpoint | 22 | 90 | 28 | 0.213 pt |
| 90% position | 67 | 66 | 7 | 0.782 pt |

The mean width error was still 99.84 pt. The light Regular transition measured 10.75 pt on Metal against 118.48 pt on SwiftUI. Interpolated subpixel differences are diagnostics. They do not establish perceptibility.

## Experimental filter and motion

The [hardware WebGPU study](../material-deep/capture.json) supplied eight paired charts and four dark phase sweeps. Against the stationary SwiftUI reference, the deeper filter improved 206 of 240 bar comparisons and 38 of 40 widths. **All 34 bar regressions and both width regressions involved Ultra Thick.** The largest increase in absolute stripe error was 0.223 RGB levels. The width errors above were much larger. This regrade does not change the shipping material.

The sweeps move the artwork in 16 one-point steps and end at the starting pixels. At each fixed location we measured the full excursion of the signed response and the largest single-step change. For both measures 48 of 60 locations varied less, nine tied and three Ultra Thick locations varied more by at most 0.0013 levels. No moving SwiftUI reference exists in this archive. Less variation alone does not prove closer motion.

## Reproduce

These are offline measurements of the December 30, 2026 recordings. The SwiftUI reference ran on macOS 27.3.1 (26C91) at 2× with Xcode 27.3. The Mac replay used scripted keys in a hidden Apple M2 Max window. Ubuntu 26.10 ARM64 used xdotool and X11 under Xvfb with software Vulkan. Windows 11 ARM64 build 26300.10251 used SendKeys at 96 DPI. Both guests ran in UTM. Playwright drove Chromium 161, Firefox 162 and WebKit 27.2 at 1× and 2× on the Mac. Only the separate experimental phase sweeps measure one-point movement. Continuous desktop and SwiftUI motion, live system preference changes, physical input, accessibility and presentation cadence remain separate checks.

Run from a full checkout with Pillow and NumPy.

```sh
python3 scripts/test_material_bars.py
python3 evidence/verification/material-bars/verify.py
```
