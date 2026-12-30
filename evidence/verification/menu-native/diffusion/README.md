# Detail through a Regular menu

The previous [frost study](../textures/README.md) found that fine stripes showed through the menu even at twice the normal frost. The glass still sampled a sharp copy of the background independently of its blur. At active Regular strength the new menu reuses the existing broad sample for that detail. This removes one texture lookup in the shader path and keeps the input color of a uniform background unchanged.

The [Mac replay](../../../../reference/interaction/MenuReplay.swift) opened Layers with a simulated pointer click and dismissed it with Escape. On macOS 27.3.1 (26C91) at 2×, SwiftUI and both versions of Glassloom ran with Keyboard Navigation on, standard contrast, motion and transparency. Each run used vertical stripes, the same stripes shifted by seven points, a photograph, raster text and the initial stripes again. All six runs restored the initial panel pixels exactly. No command fired.

## What changed when the stripes moved

Each response is the mean absolute change per RGB channel, in recorded 8-bit codes. The last column measures whether each pixel changed by the right amount **and in the right direction**. It subtracts the signed SwiftUI change from the signed Glassloom change before averaging absolute errors. Lower error is better.

| Appearance and sample | SwiftUI response | Glassloom before | Glassloom after | Change error before → after |
| --- | ---: | ---: | ---: | ---: |
| Light, original strip | 14.48 | 33.86 | 9.65 | 20.37 → 4.93 |
| Light, between commands | 7.15 | 19.39 | 7.09 | 16.29 → 3.91 |
| Dark, original strip | 7.05 | 21.58 | 9.66 | 14.64 → 2.93 |
| Dark, between commands | 5.96 | 11.59 | 6.89 | 9.03 → 3.33 |

The original strip spans 12 × 114 pt between labels and disclosure arrows. To check the rest of the face, we also sampled four horizontal gaps between commands. In the 314 × 330 pixel panel crop those gaps are rows 58, 106, 154 and 202 at columns 23–233 and 258–290 inclusive. The resulting 976 pixels exclude the original strip. On each stripe frame the verifier checks for stray ink by comparing each gap with the row two pixels below it.

The light strip now responds too little, while the dark strip still responds too much. These are settled images at two positions. Continuous motion, temporal aliasing, frame costs and presentation timing need separate measurements.

## Appearance across backgrounds

Each value below is the mean absolute RGB error against SwiftUI. Each appearance averages the four distinct backgrounds equally. The repeated stripe position only checks for stale frames.

| Region | Light before → after | Dark before → after |
| --- | ---: | ---: |
| Whole rounded panel | 13.94 → 10.89 | 9.21 → 7.03 |
| Inner two-point rim | 18.44 → 16.05 | 15.49 → 13.97 |
| Corners | 19.81 → 17.78 | 15.53 → 14.46 |
| Original strip | 10.99 → 10.34 | 7.85 → 3.98 |
| Between commands | 12.36 → 8.97 | 6.69 → 4.21 |

Every panel, rim, corner and inter-row comparison improved. One local regression remains in the original strip. On the unshifted light stripes its error rose from 9.13 to 10.17. The [per-scene scores](results.json) keep this difference visible alongside the photograph and raster text.

## What changes outside the texture test

The active Regular menu uses the broad sample already available to the shader in place of a separate detail read. Reducing the frost footprint below eight points or moving from Regular toward Frosted brings the detail contribution back gradually. The change keeps the existing uniform size. Counting one fewer explicit texture read at Regular does not establish a GPU timing improvement.

A repeat of the [flat palette sweep](../palette/README.md) retained the caption, arrow and panel improvements over the original build at all 32 stops. Compared with the intervening palette build, mean whole-panel error rose from 9.844 to 9.849 in light mode and from 9.008 to 9.020 in dark mode. The host samples and side rims were identical. Blank glass changed by at most one code per channel, so the earlier exact blank-glass equality does not hold across this change.

## Browser comparison

Run `node site/scripts/test-menu-diffusion.mjs` with the site's dependencies and Chromium installed. Add `--apple-gpu` for hardware on a Mac and `--swiftui PATH` to use the live 2× textures directory described below. The [browser probe](../../../../site/scripts/test-menu-diffusion.mjs) compares an isolated 157 × 165 pt menu against an ordinary surface with matching tint. It excludes commands, the window shadow and input timing.

On an M2 Max with Chromium 161, WebGPU and WebGL 2 improved all eight face comparisons in both the hardware and software runs. Their outputs differed by at most one code per channel. On hardware the signed stripe-change error fell from 22.27 to 9.48 in light mode and 12.89 to 4.72 in dark mode. The light strip still responded too little at 6.67 against 14.48 in SwiftUI. Clear, Frosted and inactive controls were unchanged.

## Recheck

Run `python3 evidence/verification/menu-native/diffusion/verify.py` with NumPy and Pillow. The [light](light.rgb.xz) and [dark](dark.rgb.xz) archives each hold 15 lossless RGB crops in SwiftUI, before and after order. Within each run they follow the five backgrounds above. The [verifier](verify.py) recomputes scores from the open frames and checks each archive against its digest.

For fresh captures use `scripts/compare-menu --textures --keyboard-navigation` on a Mac at 2× with a probe built from `29aed9b5d`, then repeat with the revised probe. Keep the same display, settings and SwiftUI reference. Under both `DIR/light` and `DIR/dark` place the reference in `swiftui`, the earlier probe in `before` and the revised probe in `gpui`. Pass `--capture DIR` to the verifier. Add `--check-recorded` to require identical RGB digests and measurements. The [capture checks](../../../../scripts/verify-menu-textures.py) validate the event sequence, appearance, bare host and dismissed frames before scoring the open panels. Only the open crops, host errors, display profile digests and measurement results are archived.
