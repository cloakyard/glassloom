# Standard materials with a fixed backdrop region

**Keep the current filter for 0.3 pending further testing.** The windowed prototype reduced stripe error and matched or improved motion at all five stripe widths at both scales. Two dark charts at 2× lost 0.01 in strip chroma accuracy on a 0–255 scale. That small change appears at the grader’s rounding precision. The larger problem is the transition between solid colors. The prototype closed only 0.59 pt of a 99.90 pt gap from SwiftUI.

## Comparison

[Playwright captured](capture.mjs) the materials page in Chromium 161.0.8219.4 using WebGPU through Metal on Apple M2 Max, macOS 27.3.1 (26C91). It changed the appearance, swapped the backdrop, toggled protection for small text and advanced the stripes in one-point steps. The [SwiftUI reference](../material-contrast/README.md) used 2× on the same OS. The available comparison covers the stationary chart in both appearances. The motion sweeps compare residual changes between Glassloom filters.

All four variants passed the [existing chart checks](../../../scripts/verify-material-contrast.py) in eight cases each, across both appearances, backdrop arrangements and scales. Each of the 32 charts showed wider transitions and weaker periodic signal with increasing material thickness. Across 32 protected charts, minimum primary and secondary ink contrast ratios were 5.380 and 4.742 for every variant.

Mean absolute errors across the eight cases are below. Colors use 0–255 channel values. Width measures the 10–90% transition between navy and cream. Fitting the bar signal removes the broad background trend. Peak to peak includes that trend.

| Filter | Width, pt | Bar signal | Peak to peak | Strip | Strip chroma |
| --- | ---: | ---: | ---: | ---: | ---: |
| Shipped | 99.899 | 10.828 | 7.45 | 9.643 | 11.481 |
| Compact | 99.379 | 9.791 | 6.95 | 9.609 | 11.475 |
| Balanced | 99.365 | 9.591 | 7.05 | 9.605 | 11.476 |
| Windowed | 99.309 | 10.549 | 7.05 | 9.633 | 11.479 |

The [per-layout results](results.json) include every chart where one of the six errors increased. Windowed improved all eight width, peak-to-peak and fitted signal scores. It raised strip chroma error from 16.06 to 16.07 in dark original at 2× and from 9.23 to 9.24 in dark swapped at 2×. Face error stayed the same.

## Why use more than one stripe width

A single 8 pt chart would favor Balanced for motion. Its residual change grew on finer stripes. Each column below averages the absolute channel change per one-point shift at 1× and 2× in the dark original chart. Each sweep covers one full black and white cycle and returns to the starting frame. The grader checks the bare stripe pattern and exact return before comparing five 64 × 16 pt interiors. The 13 pt width was held out until the filters were fixed.

| Filter | 4 pt | 5 pt | 8 pt | 11 pt | 13 pt |
| --- | ---: | ---: | ---: | ---: | ---: |
| Shipped | 0.044 | 1.225 | 0.914 | 1.376 | 1.519 |
| Compact | 0.194 | 1.243 | 0.781 | 1.271 | 1.435 |
| Balanced | 0.081 | 1.248 | 0.753 | 1.270 | 1.439 |
| Windowed | 0.044 | 1.215 | 0.866 | 1.343 | 1.481 |

## How to reproduce the filters

Only the intercepted page and its standard-material shader change. All filters take 16 backdrop samples. The farthest axial offset is 0.75 times the blur radius and the highest requested mip stays within the shipped bound. The planner returned identical rectangles for a Regular 160 × 80 pt panel in a 1024 × 600 pt surface, covering 31,524 pixels at 1× and 124,644 at 2×. The [earlier wider kernels](../material-split/README.md) closed more of the width gap at the cost of a larger read.

- Shipped places inner taps at ±0.25 radius with 75% of the weight per axis. All four filters form the two-dimensional weights by multiplying the horizontal and vertical weights.
- Compact places inner taps at ±0.05 radius with 60% of the weight. Both settings smoothly return to the shipped values between radii of 8 and 12 pt.
- Balanced uses Compact’s locations and weights. It moves the four inner corners toward the coarser mip and the four outer corners toward the finer mip. Both levels stay within the original mip pair.
- Windowed keeps the shipped mip and leaves blur radii up to 7 pt and from 13 pt unchanged. Smooth interpolation reaches an inner offset of ±0.05 radius with 57% of the weight at 8 pt.

Future work should test oblique lines, moving photography, intermediate scales, touch and GPU timings before changing defaults. This study provides no frame-time measurement or native platform comparison for the prototypes. A production change would need the standard branch of [shared WGSL](../../../shaders/glass.wgsl), the [Metal patch](../../../patches/gpui-0.2.2-standard-material.patch), and regeneration of the WebGL 2 and D3D11 translations with `python3 scripts/shaders.py`.

## Repeat the measurements

Run the replay from the repository root in the [measurement environment](../../../docs/integration.md). The PNG files keep only the sampled regions. Replay checks the 32 charts, 32 protected charts and 696 stripe positions against the recorded scores.

```sh
study=evidence/verification/material-bounded
python3 "$study/verify.py"
```

For a fresh run on an Apple silicon Mac, set `WEB` to the extracted Web package root. The [recorded build](capture.json) is `glassloom-bb3c45027b4ebce3`. The page and WGSL replacements rely on that source structure.

```sh
npm --prefix site run build
node "$study/capture.mjs" "$WEB" target/material-bounded-captures
python3 "$study/verify.py" --pack target/material-bounded-captures --folder target/material-bounded-report
```
