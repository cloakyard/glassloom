# What changes when the blur reaches farther?

**Keep the current shader for now.** Two experimental filters reduced the repeating stripe signal on the standard material chart. The narrower change also increased the error across the whole stripe patch. The wider one made a small panel read over three times as much background and sometimes made a thicker material look sharper. Neither change ships in the Web package.

## Comparison with SwiftUI

The [capture script](capture.mjs) tested the five standard thicknesses in Chromium 161.0.8219.4 on macOS 27.3.1 (26C91), December 30, 2026. It drove the built materials page headlessly with Playwright, adjusted the color scheme and toggled Swap backdrop colors. The extracted package was `glassloom-67ec106dc39ec3c7`. WebGPU ran on [an Apple M2 Max through Metal and on SwiftShader](capture.json). The reference was the [live SwiftUI chart](../material-contrast/README.md) on the same OS at 2×.

These are the original and swapped layouts from the prior chart study. We examined both during exploration. They are useful regression checks. The separate phase sweep below used new stripe positions.

- **Current** uses the shipped separable 1∶3∶3∶1 filter.
- **Taper** moves up to 1/32 of the weight from each inner tap to its outer neighbor. The change falls to zero as the blur increases from 7 to 11 logical pixels. Coordinates and mip levels stay unchanged.
- **Wide** keeps four close taps and places the remaining twelve on three wider rings. It uses the square root of the blur distance to spread the taps and expands the sample bounds accordingly.

The [original chart grader](../../../scripts/verify-material-contrast.py) measured each layout in light and dark at 1× and 2×, giving four comparisons per row of this table. Width is the absolute error in the 10–90% navy-to-cream transition in points. The other columns are mean absolute errors on a 0–255 scale. Smaller is closer to SwiftUI.

| Adapter | Layout | Filter | Width | Repeating signal | Peak to peak | Full strip | Face |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Metal | Original | Current | 100.10 | 10.80 | 7.70 | 9.40 | 6.60 |
| Metal | Original | Taper | 99.78 | 9.12 | 9.15 | 9.38 | 6.60 |
| Metal | Original | Wide | 40.75 | 7.90 | 7.30 | 8.71 | 6.73 |
| Metal | Swapped | Current | 99.70 | 10.86 | 7.20 | 9.88 | 8.59 |
| Metal | Swapped | Taper | 99.38 | 9.18 | 8.55 | 9.82 | 8.59 |
| Metal | Swapped | Wide | 37.76 | 7.97 | 6.35 | 9.19 | 8.24 |
| SwiftShader | Original | Current | 100.10 | 10.76 | 7.70 | 9.40 | 6.60 |
| SwiftShader | Original | Taper | 99.78 | 9.07 | 9.15 | 9.38 | 6.60 |
| SwiftShader | Original | Wide | 40.71 | 7.89 | 7.40 | 8.71 | 6.73 |
| SwiftShader | Swapped | Current | 99.70 | 10.82 | 7.20 | 9.88 | 8.59 |
| SwiftShader | Swapped | Taper | 99.38 | 9.14 | 8.55 | 9.82 | 8.59 |
| SwiftShader | Swapped | Wide | 37.85 | 7.95 | 6.35 | 9.19 | 8.24 |

The repeating signal isolates the eight-point bars from the underlying color trend. The peak-to-peak reading includes that trend. Optimizing either alone can misrepresent the other. The wide filter also reversed the expected transition width order between adjacent weights six times per adapter, across 32 adjacent pairs. The current filter and Taper kept the order in every case.

## Motion and read area

The dark chart advanced one point at a time through all 16 phases of the bars and returned to the first position. We kept 17 captures per configuration, or 204 total. The verifier checks the bare bars at the top of each image, the initial match to the dark chart and the exact return of all five sampled bands. The [results](results.json) report the average absolute channel change from one position to the next across a 64 × 16 pt interior region per material.

| WebGPU adapter | Current | Taper | Wide |
| --- | ---: | ---: | ---: |
| Metal | 0.9141 | 0.7766 | 0.6754 |
| SwiftShader | 0.9094 | 0.7688 | 0.6704 |

All three use 16 texture samples. For a 160 × 80 pt Regular panel inside a 1024 × 600 pt surface, the Web renderer planned a read region of 31,524 pixels at 1× and 124,644 pixels at 2× for both the current filter and Taper. Wide increased these to 95,744 and 380,484 pixels. These are sample bounds. The renderer can reuse samples, so this does not measure upload bytes or frame time.

The phase sweep measures residual variation in Glassloom. It has no matched moving SwiftUI reference. Continuous presentation timing, touch, WebGL 2, native desktop renderers, mobile hardware and protected text were outside this test.

## Repeat

Regrade the archived rows with the [measurement environment](../../../docs/integration.md) active. Each chart atlas contains the unfiltered pixel rows used by the chart grader. Each bar atlas contains the top line and the five stripe bands through all 17 positions.

```sh
python3 evidence/verification/material-footprint/verify.py
```

For a fresh run on an Apple silicon Mac, set `WEB` to the extracted Web package directory and build the site. Keep the test output in a separate folder.

```sh
npm --prefix site run build
study=evidence/verification/material-footprint
node "$study/capture.mjs" "$WEB" target/blur-probe
python3 "$study/verify.py" --pack target/blur-probe --folder target/blur-report
```
