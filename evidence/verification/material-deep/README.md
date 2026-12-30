# Deeper prefiltering for standard materials

**Keep the shipping filter for now.** The WebGPU prototype removed all 38 per-thickness regressions from the [eight-tap study](../material-eight/README.md). Its larger read regions and inconsistent 2× GPU cost still need work.

## What changed

The previous eight-tap filter used a blur pyramid capped at mip 4, or 16 physical pixels per texel. At 2× that covers only 8 pt. The two heaviest default radii are 11 and 13.5 pt. These two materials accounted for 30 of 38 increases in frame variation. Wider tap spacing with limited prefiltering can transmit high-frequency variation. Eighteen regressions also occurred at 1×, so the 2× cap alone cannot explain the result.

The [experiment](filter.mjs) preserves the previous reflected taps and weights. It moves 99% of the way to the next mip level and adds up to one level using two smooth ramps in logical blur radius. The [capture driver](../material-bounded/capture.mjs) serves a matching read planner only to the experimental browser page. This admits up to mip 6 at 2×. All five materials share the filter. Dark tint opacity rose from 0.70 to 0.715 on Ultra thin and from 0.87 to 0.89 on Ultra thick. A preliminary sweep at 0.70 on Ultra thin left 16 pt bars worse by 0.079 and 0.087 RGB codes per step at 1× and 2×. The final run held out 22, 24, 25 and 26 pt bars. Both stationary layouts informed the fit. This joint experiment cannot attribute the gains to any single change.

## Measured output

Playwright drove the materials page in Chromium 161.0.8219.4 on macOS 27.3.1 (26C91), Apple M2 Max, Metal WebGPU. See [adapter and module hashes](capture.json) for the pinned Web build and [SwiftUI references](../material-contrast/README.md) for stationary 2× charts. Inputs were programmatic chart swaps and one-point horizontal phase steps. These measurements cover rendered output, with no physical gesture or SwiftUI motion trace.

In the dark theme, vertical bars moved through one full period at each integer width from 3 to 26 pt. The [verifier](verify.py) checks the exposed bars, exact return, and mean absolute RGB change per step inside each of five 64 × 16 pt patches. Across 2,880 phase images, **233 of 240 cases improved, seven tied, none worsened**. All 40 held-out cases improved. Of the previous 38 regressions, 37 improved and Ultra thick on 8 pt bars at 1× tied the shipping result.

| Mean variation over 24 widths | Shipping 1× | Trial 1× | Shipping 2× | Trial 2× |
| --- | ---: | ---: | ---: | ---: |
| Ultra thin | 2.218 | 1.066 | 2.216 | 1.066 |
| Thin | 1.823 | 0.813 | 1.832 | 0.812 |
| Regular | 1.408 | 0.654 | 1.413 | 0.654 |
| Thick | 0.626 | 0.306 | 0.807 | 0.306 |
| Ultra thick | 0.308 | 0.098 | 0.408 | 0.098 |

No graded error increased against shipping on eight stationary charts spanning Light, Dark, both orders and both scales. Mean absolute transition width error fell from 99.90 to 16.71 pt. Fitted bar signal error fell from 10.83 to 1.83 RGB codes. Color patch error fell from 7.59 to 6.33, slightly above the prior trial's 6.13. The protected chart minima were 5.569∶1 and 4.859∶1. Unprotected minima were 4.378∶1 and 3.856∶1. [Full results](results.json) include both ink roles and all six stationary metrics.

## Cost and remaining work

The [driver](../material-stratified/measure.mjs) timed five panels after 24 warm-up draws per version. Eight alternating pairs of 48 passes each in [A](timing-a.json), [B](timing-b.json) and [C](timing-c.json) give 1,152 passes per version per scale. Mean time fell from 101.26 to 89.77 µs at 1×. At 2× the trial was slower in two runs and the pooled mean rose from 175.79 to 176.98 µs. The p95 stayed at 131.07 and 262.14 µs respectively. Timestamp steps were 65.536 µs. Treat the small 2× difference as inconclusive.

A 160 × 80 pt Thick panel at 2× increased its planned read area from 131,984 to 429,200 pixels (3.25×). The warm pass excludes upload and mip generation. Test a tighter read planner and time moving backdrops including those passes before promotion. Excess blur can also lower frame variation. Check moving photos, oblique sweeps, fractional scales, custom profiles, small and overlapping surfaces, other GPUs, WebGL and native paths. The shipping renderer is unchanged.

## Reproduce

Replay with NumPy and Pillow using `python3 evidence/verification/material-deep/verify.py`. For a fresh capture on a Mac with WebGPU timestamps, build the site and install its Playwright Chromium first.

```sh
out=$(mktemp -d)
study=evidence/verification
node ports/web/build.mjs "$out/web"
node "$study/material-bounded/capture.mjs" "$out/web" "$out/raw" --deep
for run in a b c; do
  node "$study/material-stratified/measure.mjs" "$out/web" --deep > "$out/timing-$run.json"
done
python3 "$study/material-deep/verify.py" --pack "$out/raw" --folder "$out/packed" --timing "$out"/timing-*.json
```
