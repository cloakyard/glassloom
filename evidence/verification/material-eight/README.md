# Eight samples for standard materials

**Keep this WebGPU prototype out of the shipping renderer.** The [twelve-sample study](../material-twelve/README.md) showed that a wider blur could improve stationary accuracy but passed too much variation from moving 4 pt bars. This experiment tests a smaller filter with stronger prefiltering on the two thinnest materials.

## Method

On December 30, 2026, Playwright drove the materials page in Chromium 161.0.8219.4 on an Apple M2 Max running macOS 27.3.1 (26C91). It used the Metal-backed WebGPU adapter recorded in [capture.json](capture.json). The page used the packaged modules from `glassloom-fa4914b36b85a3f3`. The [driver](../material-bounded/capture.mjs) changed the shader and finish only for the prototype inside the browser. The comparison used two background orders in Light and Dark, five thicknesses, and 1× and 2× display scales. The stationary [SwiftUI references](../material-contrast/README.md) ran at 2× on the same OS. We compared widths in points.

The [filter](../material-stratified/filter.mjs) uses four quarter-turn rotations each of (0.42, 3.05) and (3.89, −7.32), with opposite weights around their common mean. It reflects samples at the padded edges. The prefilter moves 99% of the way to the 8 pt sampling level for thinner materials, capped at the next mip level. The sample planner stayed unchanged. The test compares the read rectangle for a 160 × 80 pt Regular plate, leaving other sizes and overlapping layers unverified.

To choose the offsets we modeled the horizontal response to 8 pt bars and tested promising pairs on the chart. Several reversed the expected order of thicknesses or exceeded the worst color patch limit. Our first viable layout still let through more variation on 5 and 17 pt bars than the shipping filter. We raised dark tint opacity for Regular, Thick and Ultra thick from 0.75, 0.78 and 0.85 to 0.78, 0.81 and 0.87. **Only the 14 and 18 pt widths were held out** from this fit. Both stationary chart orders informed the fit. The results may depend on the exact alignment, bar direction and background.

## Stationary accuracy

No measured error increased on any of the eight charts. Each row below averages the same metric across all eight. The width error relative to SwiftUI remains slightly above the twelve-tap study’s 15.78 pt.

| Mean absolute error against SwiftUI | Shipping | Eight taps |
| --- | ---: | ---: |
| 10–90% transition width, pt | 99.90 | 17.08 |
| Fitted repeating signal, RGB codes | 10.83 | 2.76 |
| Uniform color patches, RGB codes | 7.59 | 6.13 |
| Horizontal strip, RGB codes | 9.64 | 5.94 |

The [recorded results](results.json) include all six metrics, ordering checks in the [chart grader](../material-split/verify.py), and the protected text replay. Minimum primary and secondary contrast reached 5.569∶1 and 4.816∶1 with protection enabled. Without protection the minima were 4.197∶1 and 3.697∶1.

## Motion

Each of 16 stripe widths moved one point per step through a full cycle on a dark background. The [replay](verify.py) checks the exposed input and exact return, then measures mean absolute change per channel inside five 64 × 16 pt areas. The 1,432 images cover both versions and both scales.

| Stripe width | 1× shipping | 1× eight taps | 2× shipping | 2× eight taps |
| --- | ---: | ---: | ---: | ---: |
| 4 pt | 0.0500 | 0.0190 | 0.0375 | 0.0197 |
| 5 pt | 1.1750 | 1.0986 | 1.2750 | 1.2199 |
| 17 pt | 1.5618 | 1.5464 | 1.6662 | 1.6434 |
| 14 pt, held out | 1.5411 | 0.8873 | 1.6161 | 0.9295 |
| 18 pt, held out | 1.5236 | 1.4832 | 1.6111 | 1.5896 |

Averaging the five thicknesses, variation decreased in all 32 sweeps. **38 of 160 individual measurements got worse**, 116 improved and six stayed equal. The largest increase was 0.359 RGB codes per step on Ultra thick at 2× over 9 pt bars. SwiftUI provides a stationary reference only. Lower variation can also mean excessive blur.

## GPU cost and remaining work

The [timing driver](../material-stratified/measure.mjs) warmed five panels for 24 draws per version, then alternated eight paired blocks of 48 draws. Across [A](timing-a.json), [B](timing-b.json) and [C](timing-c.json) each version completed 1,152 timed passes per scale. The prototype had lower mean time in all six comparisons. At 1× the mean fell from 101.66 to 90.06 µs and p95 stayed at 131.07 µs. At 2× the mean fell from 174.14 to 167.48 µs and p95 stayed at 262.14 µs. Timestamps are quantized in steps of 65.536 µs. An idle Windows VM and a separate Web consumer check were present during measurement. Compare each paired run internally because absolute GPU times vary with system load.

The benchmark times only a warm render pass over an unchanged backdrop. It excludes upload, mip generation, input and display latency. Resolve the per-thickness regressions and test fractional scales, oblique motion, small or overlapping surfaces, moving photos and custom blur values before considering a renderer change. This study covers one WebGPU adapter. Other GPUs, WebGL 2 and native renderers remain untested for this prototype. No production code changed.

## Repeat

Run `python3 evidence/verification/material-eight/verify.py` with NumPy and Pillow from the repository root. For fresh measurements, first build the site and install its Chromium browser. Use a Mac with WebGPU timestamps.

```sh
out=$(mktemp -d)
study=evidence/verification
node ports/web/build.mjs "$out/web"
node "$study/material-bounded/capture.mjs" "$out/web" "$out/raw" --eight
for run in a b c; do
  node "$study/material-stratified/measure.mjs" "$out/web" --eight > "$out/timing-$run.json"
done
python3 "$study/material-eight/verify.py" --pack "$out/raw" --folder "$out/packed" --timing "$out"/timing-*.json
python3 "$study/material-eight/verify.py" --folder "$out/packed" --timing "$out"/timing-*.json
```
