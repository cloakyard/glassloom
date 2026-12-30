# Standard materials on diagonal stripes and photographs

**Keep the shipping filter.** The [deeper WebGPU trial](../material-deep/README.md) improved or tied every earlier dark vertical stripe comparison. Here it increased variation in 56 of 480 diagonal stripe comparisons and 18 of 180 moving photo comparisons. The 8 pt bars accounted for 39 increases. All 18 photo increases occurred on brickwork.

The shipping WebGPU and WebGL 2 renderers gave byte-identical samples in all 132 sequences. That covers 4,596 phases and 22,980 material draws per renderer. An independent repeat reproduced all three renderers’ pixel archives byte for byte. The experimental filter ran only on WebGPU.

## Method

On December 30, 2026, Playwright used headless Chromium 161.0.8219.4 on macOS 27.3.1 (26C91), Apple M2 Max. The [capture log](capture.json) records the adapter, source images, module hashes and shader for Glassloom preview `glassloom-2fb19230da30eeba`. A [browser script](../../../site/scripts/test-material-oblique.mjs) set appearance and scale directly on the real renderer. It mounted each thickness alone in a 256 × 192 CSS pixel image. The two panels measured 160 × 80 and 56 × 32 CSS pixels. Both ran in light and dark at 1×, 1.5× and 2×.

The input was scripted. Black and white stripes moved one physical pixel per step through a full period at both 45° inclinations. Stripe width along the horizontal axis was 4, 8, 14 or 20 CSS pixels. Three photographs moved 3 physical pixels horizontally and 2 vertically per step, then reversed over the same 16 positions. Each material and the exposed source were sampled in 32 × 4 physical pixel patches at the panel center and the upper left of the canvas. The grader checks each bare phase, exact final return, all intermediate photo reversals and equal inputs between versions.

A preliminary run stamped a counter in the corner. Three deeper-filter sequences then missed exact returns by one RGB level in some samples. The final capture leaves the source intact and checks the exposed corner separately for each panel. Natural source motion now provides the phase check.

## Per-material variation

Each number is the mean absolute RGB change per step on a 0–255 scale, averaged equally across sequences. Lower values mean less transmitted motion. Excessive blur can also lower this measure. The [full results](results.json) retain all individual comparisons, including regressions.

| Material | Stripes, shipping | Stripes, trial | Higher in trial / 96 | Photos, shipping | Photos, trial | Higher in trial / 36 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ultra thin | 0.830 | 0.478 | 15 | 1.737 | 0.792 | 4 |
| Thin | 0.601 | 0.291 | 12 | 1.391 | 0.602 | 4 |
| Regular | 0.376 | 0.220 | 25 | 1.035 | 0.500 | 6 |
| Thick | 0.152 | 0.044 | 3 | 0.584 | 0.256 | 2 |
| Ultra thick | 0.052 | 0.006 | 1 | 0.334 | 0.118 | 2 |

Across all thicknesses the 8 pt bars went from 0.130 to 0.137. The largest increase was on the larger light Ultra thin panel at 1×, from 1.933 to 2.464 for 14 pt bars. The same setup showed the largest photo increase, from 0.996 to 1.174 for brickwork.

## Changing-source cost

A separate WebGPU run moved a photo behind a single 160 × 80 CSS pixel panel on a 1024 × 600 CSS pixel source. Each of eight pairs per scale alternated which version ran first. After 15 warm-up draws there were 30 measured draws per version per pair, cycling through all five thicknesses. During the last five warm-up draws the script checked full-source upload, the size of the snapshot copy, the mip pass count and the final glass pass. At 2×, Thick grew from 131,984 to 429,200 copied pixels, with four mip passes rising to six.

The timer runs from renderer entry after painting the source until the submitted queue finishes. It includes JavaScript, upload, mip generation, drawing and waiting for GPU work. Browser clock resolution was 0.1 ms. These are serialized draw times. They cannot establish presentation latency or sustained frame rates.

| Scale | Shipping median / p95, ms | Trial median / p95, ms | Shipping median with frequent reads, ms | Trial median with frequent reads, ms |
| --- | ---: | ---: | ---: | ---: |
| 1× | 1.0 / 1.3 | 1.0 / 1.3 | 3.1 | 3.1 |
| 1.5× | 1.1 / 1.4 | 1.1 / 1.3 | 5.6 | 5.6 |
| 2× | 1.2 / 1.7 | 1.2 / 1.8 | 9.0 | 9.0 |

The [default canvas](default.json) and [frequent-read canvas](read-often.json) differed by up to 7.8 ms at the median. For this moving source, keep the default Canvas 2D options and put frequent pixel reads on a separate small probe, as [Glassloom does for luminance](../../../ports/web/luminance.mjs). The timing comparison did not isolate the browser's internal memory transfers.

This study does not cover a matching SwiftUI motion recording, actual OS preference delivery, overlapping panels, protected labels, physical gestures, mobile devices or other GPUs. See [stationary SwiftUI references](../material-contrast/README.md), [moving protected labels](../material-motion/README.md) and [interrupted preference changes](../material-preferences/handoff/README.md) separately.

## Reproduce

With NumPy, run `python3 scripts/verify-material-oblique.py` and `python3 scripts/test_material_oblique.py` from the repository root. The archive shares identical streams and retains a separate digest for every sequence on every renderer. For fresh captures, use an Apple GPU and the site's Playwright Chromium.

```sh
out=$(mktemp -d)
node ports/web/build.mjs "$out/web"
node site/scripts/test-material-oblique.mjs "$out/web" "$out/raw"
node site/scripts/test-material-oblique.mjs "$out/web" "$out/default" --time
node site/scripts/test-material-oblique.mjs "$out/web" "$out/frequent" --read-often
python3 scripts/verify-material-oblique.py --pack "$out/raw" --folder "$out/graded" \
  --timings "$out/default/timing.json" "$out/frequent/timing.json"
```
