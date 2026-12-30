# Wider blur with 16 samples

**Keep the shipping filter.** The prefiltered version brought the five standard material thicknesses closer to SwiftUI across all eight charts. It reduced changes between adjacent stripe positions at every tested width, including 7 and 17 pt. It also took more GPU time, especially at 2×.

## Comparison

On December 30, 2026, Chromium 161.0.8219.4 ran the [materials page](../../../site/src/pages/showcase/materials.astro) with [WebGPU through Metal](capture.json) on an Apple M2 Max, macOS 27.3.1 (26C91). Playwright changed appearance, swapped the colors and toggled small text protection at 1× and 2×. The [SwiftUI charts](../material-contrast/README.md) supplied the reference pixels. Both arrangements informed the experiment. They are calibration data.

The [test filter](filter.mjs) distributes sixteen taps across both axes in four rotated groups. Near the boundary it reflects the offset once, then clamps it to the surface plus the existing blur allowance. Weight moves from the center toward the outside as thickness increases. The test refits tone and opacity for the wider average. The planner and text protection algorithm stay unchanged. Both variants retained the baseline read rectangle for a 160 × 80 pt probe.

| Mean absolute error across eight charts | Shipping | Wider | Wider with prefilter |
| --- | ---: | ---: | ---: |
| Transition width in points | 99.90 | 14.61 | 14.66 |
| Repeating bar signal | 10.83 | 2.97 | 2.80 |
| Face color | 7.59 | 5.34 | 5.38 |
| Color strip | 9.64 | 5.47 | 5.44 |

All [six chart metrics](results.json) improved on average in each arrangement. No chart had a higher error on any of the six metrics. The replay also checks the order of transition widths and bar attenuation across all five thicknesses.

## Movement and text

Each stripe advances one point at a time through a complete period. The replay checks the unfiltered strip and the return to the original frame. A smaller mean absolute change inside the material indicates less transmitted variation. This measurement alone cannot distinguish reduced shimmer from too much blur.

The first experiment increased change at 4 pt from 0.050 to 0.067 at 1×. Minimum ordinary secondary text contrast fell from 3.677∶1 to 3.575∶1. The second moved the two thinnest materials 80% toward the regular material’s mip level and lowered both dark tint values by four codes.

| Stripe width | 1× shipping | 1× prefiltered | 2× shipping | 2× prefiltered |
| --- | ---: | ---: | ---: | ---: |
| 4 pt | 0.050 | 0.014 | 0.038 | 0.011 |
| 5 pt | 1.175 | 0.239 | 1.275 | 0.257 |
| 7 pt | 0.982 | 0.227 | 1.036 | 0.285 |
| 8 pt | 0.894 | 0.273 | 0.934 | 0.337 |
| 11 pt | 1.366 | 0.328 | 1.386 | 0.418 |
| 13 pt | 1.487 | 0.363 | 1.552 | 0.430 |
| 17 pt | 1.562 | 0.290 | 1.666 | 0.328 |

Minimum protected primary and secondary contrast reached 5.582∶1 and 4.831∶1 respectively. Ordinary text still reached lows of 4.197∶1 and 3.697∶1. Keep small text protection enabled where contrast is critical.

## GPU cost

The [timing driver](measure.mjs) renders five 896 × 88 pt rows in a 960 × 540 pt canvas. Each version warms for 24 submissions. It then alternates the order of eight paired blocks of 48 draws, waiting for the queue after each draw. Three independent browser launches produced [run A](timing-a.json), [run B](timing-b.json) and [run C](timing-c.json). The verifier matches both shader and finish digests to the pixel captures.

| Scale | Shipping mean | Prefiltered mean | p95 for both |
| --- | ---: | ---: | ---: |
| 1× | 105.07 µs | 109.28 µs | 131.07 µs |
| 2× | 179.60 µs | 210.09 µs | 262.14 µs |

WebGPU timestamps cover one warm render pass over a reused backdrop. Observed timestamp steps were 65.536 µs, so equal p95 values leave room for smaller differences. These measurements exclude artwork upload, rebuilding the blur pyramid, input and presentation. They cannot establish frame rate or a performance lead over SwiftUI.

Before adopting the filter, reduce the 2× cost and test animated photos, diagonal detail, small surfaces and fractional movement. Confirm reads near clipped edges, fractional scales, other GPU backends and live system preference changes. The public renderer still uses the original filter.

## Repeat

Run `python3 evidence/verification/material-stratified/verify.py` with NumPy and Pillow for the archived checks. For fresh traces, build the site, install the site's Playwright Chromium, and set `WEB` to the extracted preview directory containing the versioned module folder. Use a hardware adapter that supports WebGPU timestamp queries.

```sh
out=$(mktemp -d)
study=evidence/verification/material-stratified
node evidence/verification/material-bounded/capture.mjs "$WEB" "$out/raw" --stratified
node "$study/measure.mjs" "$WEB" > "$out/timing.json"
python3 "$study/verify.py" --pack "$out/raw" --folder "$out/packed" --timing "$out/timing.json"
```

The pack step regrades the chart limits and writes new measurements. Run the verifier again with `--folder "$out/packed"` to check the direction of the recorded changes. Keep the archived results available for comparison.
