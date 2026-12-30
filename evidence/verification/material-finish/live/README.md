# Material changes on a mounted browser surface

Firefox and WebKit restored the five materials **pixel for pixel on all 20 returns**. Both engines also reproduced the narrow transition seen in the [earlier Chromium chart](../README.md). In light appearance at 2×, Regular crossed the navy and cream boundary in 10.75 points. The SwiftUI reference took 118.48 points. Matching across browsers still leaves a substantial difference from SwiftUI.

## What changed during the test

On December 30, 2026, Playwright ran the [Material chart](../../../../site/src/pages/showcase/materials.astro) from Glassloom 0.3 preview `glassloom-b0d7979184ed1a70` on macOS 27.3.1 (26C91). The [earlier package test](../../../../site/scripts/test-material-package.mjs) selected opaque rendering on Firefox and WebKit. This run required live WebGL 2 on Firefox 162.0.1 and WebGPU on WebKit 27.2 before the first capture.

Each browser ran once at [1×](web/firefox-1/host.json) and once at [2×](web/webkit-2/host.json). A single mounted chart received eight browser media change events. Two appearance changes happened while increased contrast held the chart solid and two happened while the chart was live. The first return from solid used the swapped backdrop and the second used the original. Space toggled the backdrop checkbox, which retained focus through all 13 captures per run. The test checked canvas visibility, backend and availability of the blur and solid controls.

The [results](results.json) cover 52 chart states and 32 media changes. Each run restored the light and dark live charts, both increased-contrast charts and the final light chart exactly. With increased contrast, the lowest measured ink ratios were 8.36∶1 in light appearance and 7.93∶1 in dark appearance. A second full replay matched all 52 screenshots. Identical RGB frames share one PNG per run. Each `states.json` maps the captures to those files.

## Spatial transition widths

The [existing measurement](../../../../scripts/verify-material-contrast.py) records the distance between 10% and 90% of the luminance change, in logical points. These are the original backdrop values. The two browser engines agreed to the reported precision in both backdrop orders.

| Appearance and renderer | Ultra Thin | Thin | Regular | Thick | Ultra Thick |
| --- | ---: | ---: | ---: | ---: | ---: |
| Light, browsers 1× | 9.09 | 9.89 | 10.50 | 15.81 | 16.77 |
| Light, browsers 2× | 9.11 | 10.04 | 10.75 | 12.93 | 15.35 |
| Light, SwiftUI 2× | 113.98 | 112.41 | 118.48 | 114.46 | 96.15 |
| Dark, browsers 1× | 9.31 | 9.60 | 11.12 | 15.26 | 20.41 |
| Dark, browsers 2× | 9.34 | 9.49 | 10.80 | 12.91 | 16.81 |
| Dark, SwiftUI 2× | 113.64 | 114.71 | 109.68 | 115.57 | 114.57 |

The eight-point stripes also remain more visible in Ultra Thin. In the light 2× captures, the fitted repeating signal was 26.03 RGB levels in [Firefox](web/firefox-2/light-normal.png) and [WebKit](web/webkit-2/light-normal.png) against 0.23 in [SwiftUI](../../material-contrast/swiftui/light-normal.png). The reference is the existing macOS 27.3.1 key-window replay. Browser preferences were emulated. OS preference delivery, Reduce Transparency, physical touch, frame pacing and mobile presentation remain outside this test.

## Reproduce

From the repository root, regrade the saved captures with Python, NumPy and Pillow.

```sh
python3 scripts/verify-material-live.py
```

For a fresh run use a GPU-capable Mac, the built site under `site/dist`, the site's Playwright browsers and an extracted Web package in `GLASSLOOM_WEB_PACKAGE`. The [capture script](../../../../site/scripts/test-material-live.mjs) loads the chart markup and scoped styles from the built site and imports the library, layout CSS and shader from the package.

```sh
out=$(mktemp -d target/material-live.XXXXXX)
node site/scripts/test-material-live.mjs "$GLASSLOOM_WEB_PACKAGE" "$out/raw"
python3 scripts/verify-material-live.py --pack "$out/raw" --folder "$out/graded"
```
