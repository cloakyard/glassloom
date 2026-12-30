# Preserving detail during a slow pan

**Keep the shipping filter.** A ninth sample restored movement under dark Ultra Thick in both photographed brickwork tests. It also made 1,010 of 7,120 signed stripe changes less accurate than the shipping renderer. A lower mean error alone obscures those regressions.

## Details visible through the plate

The [earlier experiment](../material-factorial/README.md) found that increasing blur without changing the finish erased a small movement. We tested two [new sampling choices](filter.mjs) on the same finish. The first stops at a mip footprint of 16 logical pixels. The second keeps that cap and mixes in a center sample at 25% weight, with a footprint up to 4 logical pixels.

The eight source offsets in the short reversal were 88, 58, 34, 15, 4, 0, 4 and 15 px. At each sampled position under the labels and along the registration columns, we measured the range of each RGB channel over the eight frames. The table gives the largest range in 8-bit levels. A zero means all those positions stayed constant.

| Ultra Thick brickwork | Shipping | Deeper sampling | Capped | Capped with center |
| --- | ---: | ---: | ---: | ---: |
| Original crop, Dark | 3 | 0 | 0 | 3 |
| New crop, Dark | 2 | 0 | 1 | 2 |
| New crop, Light | 2 | 0 | 1 | 1 |

The second path places the 160 × 80 px crop one quarter down the photograph. It also introduces the astronaut image alongside brickwork, rocket and Chelsea. Both paths include a split between black and white. Shipping and the nine-sample variant showed movement in every live region we checked. Matching response range does not establish agreement with SwiftUI on photographic motion.

## Stripe and stationary errors

The [results](results.json) compare both variants with the two archived controls and the [SwiftUI reference](../material-phases/README.md). Errors use mean absolute differences, in 8-bit channel levels except where indicated.

| Measurement | Shipping | Deeper sampling | Capped | Capped with center |
| --- | ---: | ---: | ---: | ---: |
| Stripe RGB | 13.696 | 8.959 | 8.993 | 10.337 |
| Signed stripe change | 1.509 | 0.624 | 0.652 | 1.010 |
| Changes worse than shipping | 0 | 45 | 106 | 1,010 |
| Stationary face RGB | 7.592 | 8.825 | 8.725 | 7.785 |
| Transition width, pt | 99.899 | 20.665 | 21.404 | 33.024 |

Capping alone preserved all 7,120 stripe color improvements but worsened 38 of 40 static faces. With the center sample, 13 stripe colors and 25 faces regressed. On a 160 × 80 pt Ultra Thick panel at 2×, both variants cut the planned backdrop area from 439,824 to 220,176 pixels. Shipping still reads less at 138,000 pixels. These are planned areas. GPU duration, memory traffic and presentation cadence remain unmeasured.

## Conditions and reproduction

On December 30, 2026, headless Chromium 161 on Metal WebGPU ran on an Apple M2 Max with macOS 27.3.1 (26C91). The [capture](capture.json) records shader, planner and finish hashes for each new version. Both programs ran only in intercepted browser pages. The tests used the same 1× and 2× charts and scripted one-point stripe shifts as the original study. The 2× text replay checked 768 new paired screenshots with scripted appearance, contrast and transparency changes. All 7,680 protected labels met 4.5∶1. The minimum live ratio was 4.6299∶1. The new photo crops use fresh samples for every variant. Only the original chart and center-crop controls come from the earlier archive.

Regrade with Python, NumPy and Pillow.

```sh
d=evidence/verification/material-cap
python3 "$d/verify.py"
python3 "$d/test_cap.py"
```

To capture on Apple silicon, build the site first and install its Playwright Chromium. Run these commands in the repository root.

```sh
set -eu
out=$(mktemp -d)
node ports/web/build.mjs "$out/web"
export GLASSLOOM_WEB_PACKAGE="$out/web"
mkdir "$out/photos" "$out/quarter"
for variant in cap center; do
  node evidence/verification/material-bounded/capture.mjs "$out/web" "$out/$variant" --deep "--$variant"
  node site/scripts/test-material-motion.mjs "$out/photos/$variant" --apple-gpu --factorial="$variant"
done
for variant in base sampling cap center; do
  node site/scripts/test-material-motion.mjs "$out/quarter/$variant" --apple-gpu --factorial="$variant" --quarter
done
python3 evidence/verification/material-cap/verify.py --pack "$out" --folder "$out/packed"
```
