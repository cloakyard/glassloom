# The iPad lens contracts before lift

During a 600 ms press, the SwiftUI lens narrowed to **84 pt while the finger was still down**. It reached that width about 370 ms into the press, held it through 403 ms, then expanded to 97 pt by lift. Moving the contraction to the release event would miss the first trough. At the sample near 387 ms the previous Web draw spanned 96.50 pt and the revised draw spanned 85.27 pt.

## Reference and input

Xcode 27.3 drove XCTest on five disposable iPad A16 simulators running iPadOS 27.3, light appearance, portrait, 820 × 1180 pt at 2×. Each ran the SwiftUI [Search return fixture](../../../../../../../reference/search-tabs/SearchBackTests.swift). After two taps, XCTest held Listen at (303.75, 54). The first three recordings used the original 300 ms press. The [long](long/frames.json) and [intermediate](mid/frames.json) recordings changed only the duration of the last press to 0.6 and 0.45 seconds in disposable fixture copies. Each test verified that Listen was selected and that the search field and keyboard stayed closed.

The first changed lettering marks down and the last detached Search button marks lift. These image anchors give [298.3](../../repeats/one/lens.csv), [283.3](../../repeats/two/lens.csv), [281.7](../../repeats/fresh/lens.csv), [593.3](long/lens.csv) and [448.3](mid/lens.csv) ms. The two additional recordings retain only their last take, numbered 1 in each CSV. These are inferred intervals. An [independent instrumented recording](../../repeats/README.md#separate-timing-diagnostic) illustrates how they differ from app receipt times.

## Measurements

Chromium 161.0.8219.4 on macOS 27.3.1 used Apple M2 Max hardware with WebGPU and WebGL 2 over ANGLE Metal. Playwright sent trusted touch to the corresponding Guide tab in packaged Coastline at the same viewport and scale. The [tablet replay](../../../../../../../site/scripts/test-search-tablet.mjs) advances the animation clocks at every movie timestamp. The comparison uses the submitted geometry of the layer with higher opacity, preferring the lens on ties. One CSS pixel corresponds to one point.

The table gives mean absolute center x and width errors in points for the [previous](transit/) and [revised](candidate/) packages. Each interval excludes its start and includes its end. The 300 ms holds contribute 60 samples, the 600 ms hold contributes 38 and the 450 ms hold contributes 29. The 450 ms hold was captured after tuning as an independent test. Its two Web replays check repeatability and count only once. The two renderers agree within 0.02 pt at each scored sample. The table reports WebGPU results for `glassloom-8bb8b2bd99fa8b2d` and `glassloom-577840400288fb5c`.

| Hold | Time relative to lift | Poses | Previous x / width | Revised x / width |
| --- | ---: | ---: | ---: | ---: |
| 300 ms | −100 to 0 ms | 19 | 0.96 / 2.77 | 0.66 / 1.58 |
| 300 ms | 0 to 100 ms | 20 | 5.75 / 13.94 | 1.12 / 2.54 |
| 300 ms | 100 to 200 ms | 21 | 6.26 / 16.12 | 0.41 / 1.43 |
| 450 ms | −250 to −100 ms | 9 | 1.73 / 6.04 | 0.37 / 1.92 |
| 450 ms | −100 to 0 ms | 6 | 4.19 / 12.41 | 0.56 / 1.17 |
| 450 ms | 0 to 100 ms | 7 | 5.35 / 10.84 | 0.50 / 1.58 |
| 450 ms | 100 to 200 ms | 7 | 2.21 / 4.41 | 0.28 / 1.43 |
| 600 ms | −400 to −100 ms | 19 | 3.32 / 9.52 | 0.89 / 2.59 |
| 600 ms | −100 to 0 ms | 6 | 4.32 / 9.03 | 1.03 / 0.47 |
| 600 ms | 0 to 100 ms | 7 | 1.49 / 4.27 | 0.35 / 1.05 |
| 600 ms | 100 to 200 ms | 6 | 0.33 / 1.96 | 0.31 / 1.90 |

Across all 127 samples, mean center error fell from 3.62 to 0.65 pt, and mean width error fell from 9.31 to 1.79 pt. The largest remaining errors were 2.12 pt in center and 5.74 pt in width. The long press also shows a tradeoff. In the last 100 ms before lift, mean left edge error rose from 0.22 to 0.90 pt while right edge error fell from 8.84 to 1.16 pt. In the first 100 ms after the intermediate hold, left edge error rose from 0.52 to 1.22 pt while right edge error fell from 10.76 to 0.90 pt.

## Recheck and inspect

The [checker](../../../../../../../scripts/check-search-hold-release.py) reads 12-pixel-high grayscale strips centered on y 54 pt from the original 2× recordings. It checks that every strip reduces exactly to the matching frame in the retained 1× images. The [one](one.png), [two](two.png), [fresh](fresh.png), [long](long.png) and [intermediate](mid.png) strips stack frames in capture order. A scan from outside the rim finds the sharpest drop in mean gray level in two regions between label strokes, x 234–271 and 328–366 pt. It requires a drop of at least 12 and a margin of 2 over competing edges more than 3 pt away. The checker rejects ambiguous samples. It leaves the original wider-area contour measurements intact.

Run the first command from the repository root with NumPy and Pillow for an offline check and frame-by-frame CSV. For a live rerun, install the site's Playwright Chromium and set `GLASSLOOM_WEB_PACKAGE` to an extracted package. Choose a new output directory.

```sh
python3 scripts/check-search-hold-release.py --trace target/hold-release.csv
python3 scripts/check-search-hold-release.py --measure target/hold-replay
```

The regression limits apply separately to each interval. Center and width errors may average at most 1.25 and 3 pt, with peaks of 2.5 and 6 pt. The checker also tests for regressions against the [previous package](transit/one-two-webgpu.json) beyond a 0.02 pt rounding allowance.

These fixtures cover one route, label pair and direction. More hold lengths, label widths, right-to-left transitions and physical touch remain open. Displayed pixel fidelity, optical blending, perceived timing and frame delivery require separate measurements.
