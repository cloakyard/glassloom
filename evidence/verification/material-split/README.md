# Standard material blur with four close taps and twelve wider taps

**Keep this experiment out of the default renderer.** On the five standard materials, the Vivid prototype reduced the average error in transition width from 99.90 to 38.18 pt while keeping all thicknesses in order. A Regular panel needed about 2.26 times the planned backdrop area. The extra area could matter for partial redraws and surfaces stacked over one another.

## What changed

The [capture](capture.mjs) uses the packaged Web app `glassloom-b0d7979184ed1a70`. It intercepts modules for the experiment only. All variants use 16 blur taps at the shipped mip level. The three prototypes average four samples at the existing inner corners and twelve farther out. Rotating three offset pairs by quarter turns gives twelve distinct outer coordinates on each axis. The sampling bounds expand by the longest offset on either axis.

| Variant | Outer spacing in points, for blur distance u | Fraction of weight on close taps | Saturation setting |
| --- | --- | --- | ---: |
| Base | Shipped 1∶3∶3∶1 filter | Shipped weights | 130% |
| Split | min(u, 4 + 0.4u) | 0.50 − 0.025(u − 6.5), limited to 0.30–0.50 | 130% |
| Extended | min(1.2u, 5 + 0.5u) | 0.45 − 0.025(u − 6), limited to 0.20–0.45 | 130% |
| Vivid | Same as Extended | Same as Extended | 200% |

The widest tap sits 5.5 spacings from the center along one axis. The extra color in Vivid comes from the page's existing saturation control. Comparing Extended with Vivid isolates that setting.

## Comparison with SwiftUI

The [recorded run](capture.json) used Chromium 161.0.8219.4 and WebGPU on Apple M2 Max through Metal, macOS 27.3.1 (26C91). Playwright changed the appearance, swapped the backdrop, toggled small text protection and advanced the stripe phase. The reference is the [live SwiftUI chart](../material-contrast/README.md) at 2× on the same OS. Each row averages the four light and dark comparisons at 1× and 2× for one arrangement.

The [existing grader](../../../scripts/verify-material-contrast.py) measures the 10–90% transition across the navy and cream boundary. Other errors are in 0–255 channel values. The bar signal separates the repeating pattern from the broad color transition. Peak to peak includes both. Smaller errors are closer to SwiftUI.

| Layout | Variant | Width error, pt | Bar signal | Peak to peak | Strip | Face | Strip chroma |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | Base | 100.10 | 10.80 | 7.70 | 9.40 | 6.60 | 14.62 |
| Original | Split | 51.83 | 9.24 | 6.80 | 8.70 | 6.47 | 15.01 |
| Original | Extended | 37.40 | 8.14 | 6.60 | 8.63 | 6.60 | 15.35 |
| Original | Vivid | 36.90 | 8.12 | 6.20 | 8.51 | 6.41 | 14.57 |
| Swapped | Base | 99.70 | 10.86 | 7.20 | 9.88 | 8.59 | 8.34 |
| Swapped | Split | 53.18 | 9.35 | 6.15 | 9.18 | 8.28 | 9.07 |
| Swapped | Extended | 40.07 | 8.20 | 5.60 | 9.11 | 8.20 | 9.58 |
| Swapped | Vivid | 39.45 | 8.20 | 5.35 | 9.11 | 8.41 | 8.97 |

Every variant kept increasing transition widths and decreasing fitted signals through all 32 adjacent pairs. **Extended failed the dark original chart at both scales.** Its strip chroma error reached 17.29 against a limit below 17. Split peaked at 16.92 and Vivid at 16.52. Both passed all eight chart checks. Vivid still lost some color accuracy on the swapped layout. These charts also informed the prototype parameters, so an independent photo study is needed.

## Text, motion and read area

The [text grader](../../../scripts/verify-material-text.py) compares each ink rectangle with the face between the rectangles. The table shows the minimum ratio across both roles, both appearances, both layouts, both resolutions and all five thicknesses. The [results](results.json) keep primary and secondary minima separately. Only protected text cleared 4.5 across these samples.

| Variant | Default ink | Protected ink | Mean phase change | Regular read area at 1× | At 2× |
| --- | ---: | ---: | ---: | ---: | ---: |
| Base | 3.677 | 4.742 | 0.9141 | 31,524 | 124,644 |
| Split | 3.677 | 4.742 | 0.7796 | 60,900 | 241,604 |
| Extended | 3.677 | 4.783 | 0.6821 | 71,300 | 280,896 |
| Vivid | 3.681 | 4.783 | 0.6824 | 71,300 | 280,896 |

The [phase test](../material-footprint/README.md) advances the dark chart by one point through 16 positions and checks exact return. Mean absolute channel change measures residual variation over five 64 × 16 pt regions. The read area comes from the renderer's plan for a 160 × 80 pt Regular panel in a 1024 × 600 pt surface. Frame time, upload bytes, diagonal detail, touch, moving SwiftUI comparisons, WebGL 2 and other platforms remain unmeasured here.

## Repeat

Run from the repository root with the [measurement environment](../../../docs/integration.md) active. Each chart PNG preserves the samples used by the graders and blanks unused pixels. The bars use the [previous study's atlas format](../material-footprint/verify.py). The replay requires both known Extended failures and checks the other 30 charts against the existing limits.

```sh
study=evidence/verification/material-split
python3 "$study/verify.py"
```

For a fresh capture on an Apple silicon Mac, set `WEB` to the extracted Web package root. The prototype generator expects the same shader and planner source patterns as the recorded build.

```sh
npm --prefix site run build
node "$study/capture.mjs" "$WEB" target/material-split-captures
python3 "$study/verify.py" --pack target/material-split-captures --folder target/material-split-report
```
