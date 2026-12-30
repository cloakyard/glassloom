# Separating blur and finish on moving materials

**Keep the current defaults.** The experimental sampler with the shipping finish came closer to SwiftUI on **all 7,120** individual stripe color measurements. It also erased a small change under the darkest brickwork sample and increased the stationary face error on 38 of 40 plates. These failures matter for a surface intended to show movement through the glass.

The [previous experiment](../material-deep/README.md) changed both the blur and the finish. We crossed the two choices in a single browser run. Sampling includes the eight taps, mip levels and matching read planner. Finish includes the five tint opacities and tone values in both appearances. The original and combined runs reproduced every measured cell in the [moving stripe comparison](../material-phases/README.md).

| Mean absolute error | Shipping | Sampling alone | Finish alone | Both |
| --- | ---: | ---: | ---: | ---: |
| Stripe RGB | 13.696 | 8.959 | 17.671 | 10.612 |
| Departure from each cell’s cycle mean | 8.389 | 2.616 | 12.291 | 3.435 |
| Signed step between phases | 1.509 | 0.624 | 2.163 | 0.779 |
| Stationary face RGB | 7.592 | 8.825 | 9.442 | 6.329 |
| Transition width in points | 99.899 | 20.665 | 99.685 | 16.715 |

The rows other than width use 0–255 sRGB code levels. The [results](results.json) keep the effect of each change under both settings of the other factor. For example, changing just the finish increased stripe RGB error by 3.975 with the shipping sampler and by 1.653 with the experimental one. The finish helped stationary colors only when combined with the experimental sampler. Keep the shipping palette as the control for the next sampling experiment.

## What still failed

With sampling alone, 6,979 signed steps improved, 96 tied and 45 regressed. The worst increase, 0.0625 levels, occurred on dark Ultra Thin at 2× when 4 pt bars moved from phase 3 to 4. Both transition width regressions involved Ultra Thick. At 2× a 160 × 80 pt Thick panel still calls for 429,200 backdrop pixels, up from 131,984. This study measures planned read bounds. It does not time the renderer.

Widths 22, 24, 25 and 26 pt were held out of the earlier filter fit. On these 1,940 dark samples, sampling alone reduced every stripe RGB, cycle departure and signed step error. Mean signed step error fell from 1.508 to 0.493. These widths have now been measured repeatedly. Future tuning needs fresh scenes.

## Small text over photographs

The [label replay](../../../site/scripts/test-material-motion.mjs) measured 5,120 protected labels over four photographs and a moving black-and-white boundary. The minimum live contrast was 4.6299∶1 across all four versions. The lowest solid contrast was 4.5823∶1. The separate stationary chart measured 320 protected primary and secondary ink samples above 4.5∶1. Among the 320 unprotected samples, 6 shipping, 6 sampling-only, 14 finish-only and 6 combined samples fell below 4.5∶1.

During an initial continuous pan, the sampled background under both text roles on dark Ultra Thick stayed constant as brickwork moved. We repeated the same eight source offsets (88, 58, 34, 15, 4, 0, 4, 15 px) on every version. The largest channel range at any sampled position under that plate was **3, 0, 4 and 1** respectively in table order. The zero reproduced only with sampling alone. This result concerns the measured label interiors and registration columns. Other thicknesses in the same frames still changed. The [independent test](../../../scripts/test_material_factorial.py) reads the blank half of the paired captures directly. The photographs check response and text contrast. Matching SwiftUI photo frames remain unverified.

## Conditions and replay

Playwright ran headless Chromium 161 on Metal WebGPU, Apple M2 Max, macOS 27.3.1 (26C91), December 30, 2026. The [record](capture.json) identifies the package, adapter and code hashes for each combination. The experiment supplied variants to isolated browser pages. No distributed renderer changed. The [SwiftUI fixture](../material-phases/README.md) used Xcode 27.3, key Aqua and Dark Aqua windows at 2×, standard contrast and transparency. Stripe sweeps used one-point changes. Web tests covered dark bars 3–26 pt and light bars 8 pt at 1× and 2×, with 5,896 motion captures and 64 stationary charts. The protected text replay used 512 matched screenshots at 2× with scripted appearance and accessibility settings. Physical input, presentation timing and other devices remain separate checks.

Run these checks from a full checkout with Pillow and NumPy. A passing archive check reproduces the failed cases above.

```sh
python3 scripts/test_material_factorial.py
python3 evidence/verification/material-factorial/verify.py
```

For a fresh recording, build the site and install its Playwright Chromium on an Apple silicon Mac. The [grader](verify.py) checks both original treatments against the earlier recorded cells before retaining only the two new sets of stripe tables. It checks all four sets of chart samples, paired glyph and background pixels, frame stamps, photo offsets and module hashes on replay.

```sh
out=$(mktemp -d)
node ports/web/build.mjs "$out/web"
node evidence/verification/material-bounded/capture.mjs "$out/web" "$out/raw" --deep --factorial
mkdir "$out/matched"
for variant in base sampling finish deep; do
  GLASSLOOM_WEB_PACKAGE="$out/web" node site/scripts/test-material-motion.mjs \
    "$out/matched/$variant" --apple-gpu --factorial="$variant"
done
python3 evidence/verification/material-factorial/verify.py --pack "$out" --folder "$out/packed"
```
