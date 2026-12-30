# Twelve samples for standard materials

**Keep the shipping filter.** A twelve-sample version of the [wider filter](../material-stratified/README.md) came closer to SwiftUI than the shipping filter on every stationary chart. The prototype transmitted more variation than the shipping filter on moving 4 pt stripes. It also took more GPU time at 2× in all three launches.

## Stationary comparison

On December 30, 2026, Playwright drove the packaged materials page in Chromium 161.0.8219.4 through WebGPU on an M2 Max running macOS 27.3.1 (26C91). The [recorded run](capture.json) used `glassloom-f2e7a9edc014537e`. It compared five thicknesses in both appearances, both backdrop orders and at 1× and 2×. The [SwiftUI reference](../material-contrast/README.md) ran at 2× on the same OS. We compared in points and averaged across the eight charts. Both orders informed the fit.

| Mean absolute error against SwiftUI | Shipping | Twelve taps |
| --- | ---: | ---: |
| 10–90% transition width, pt | 99.90 | 15.78 |
| Fitted repeating signal, RGB codes | 10.83 | 2.59 |
| Uniform color patches, RGB codes | 7.59 | 5.19 |
| Horizontal strip, RGB codes | 9.64 | 5.46 |

None of the [six recorded errors](results.json) increased on any chart. All five transitions stayed in thickness order. Protected primary and secondary text reached minima of 5.625∶1 and 4.853∶1 respectively. Ordinary text fell to 4.298∶1 and 3.785∶1. Keep small-text protection available.

The [experiment](../material-stratified/filter.mjs) uses three groups of four quarter-turn rotations. We selected their coordinates by fitting the horizontal bar response and checking transition order and color limits. The first eight-tap and twelve-tap layouts reversed the order of bar attenuation. The final twelve-tap layout retains the earlier prefilter, reflected edges and tint settings. The planned backdrop rectangle stayed the same in the 160 × 80 pt Regular probe.

## Movement and cost

We fixed the offsets before testing the new 6, 9 and 15 pt widths. Playwright advanced the dark original stripes one point per step through a complete cycle. The verifier checks the raw bars and exact return before measuring the mean absolute change per channel inside five 64 × 16 pt regions. The [full sweeps](results.json) cover ten widths at both scales. Motion decreased on 18 of 20 sweeps. SwiftUI provides the stationary target only. A smaller change can also indicate excessive blur.

| Width | 1× shipping | 1× prototype | 2× shipping | 2× prototype |
| --- | ---: | ---: | ---: | ---: |
| 4 pt, regression | 0.050 | 0.142 | 0.038 | 0.140 |
| 6 pt, held out | 1.092 | 0.673 | 1.125 | 0.783 |
| 9 pt, held out | 1.092 | 0.348 | 1.111 | 0.445 |
| 15 pt, held out | 1.582 | 0.931 | 1.670 | 1.012 |

Each [timing run](../material-stratified/measure.mjs) warmed the renderer for 24 draws then alternated eight paired blocks of 48 draws. Across [A](timing-a.json), [B](timing-b.json) and [C](timing-c.json) each version rendered 1,152 passes per scale. At 1×, mean GPU time fell from 101.89 to 98.65 µs with p95 unchanged at 131.07 µs. At 2×, mean time rose from 173.80 to 184.38 µs and p95 from 196.61 to 262.14 µs. The p95 difference is one timestamp step. These figures cover only a warm five-panel draw over an unchanged backdrop. Uploads, pyramid generation, input latency and presentation remain unmeasured.

Address fine stripes and 2× cost before considering adoption. Other GPUs, desktop ports, small surfaces, fractional movement, animated photos and oblique stripes remain unverified. No system preferences changed.

## Repeat

Run `python3 evidence/verification/material-twelve/verify.py` from the repository root with NumPy and Pillow. The offline replay checks the archived failure alongside the improvements. For fresh captures build the site and set `WEB` to the built package root containing its versioned module folder. Use the site's Chromium with WebGPU timestamps on Apple silicon.

```sh
out=$(mktemp -d)
study=evidence/verification
node "$study/material-bounded/capture.mjs" "$WEB" "$out/raw" --twelve
node "$study/material-stratified/measure.mjs" "$WEB" --twelve > "$out/timing.json"
python3 "$study/material-twelve/verify.py" --pack "$out/raw" --folder "$out/packed" --timing "$out/timing.json"
python3 "$study/material-twelve/verify.py" --folder "$out/packed" --timing "$out/timing.json"
```
