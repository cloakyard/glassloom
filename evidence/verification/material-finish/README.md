# Live material text and blur

The five standard materials now use thickness-dependent foreground opacity on desktop and Web. Resolve both ink roles from the configured material when the appearance changes. On dark Ultra Thin over the light chart band, primary and secondary ink measured **4.17∶1 and 3.68∶1** on Metal. For smaller text, [request increased contrast](../../../docs/integration.md#choose-a-standard-material). The lowest increased-contrast ratio was 8.36∶1 in light and 7.93∶1 in dark across the chart.

## What changed

We reran the [preceding chart](../material-contrast/README.md) on December 30, 2026 against the same macOS 27.3.1 (26C91) SwiftUI reference at 2×. Both arrangements informed this refinement. The [report](results.json) compares each renderer, appearance and background arrangement separately. Every row in the table averages 28 equally weighted live comparisons. Error measures use the five thicknesses in each comparison. Lower is closer to SwiftUI.

| Measurement | Previous | Revised |
| --- | ---: | ---: |
| Primary ink, mean absolute RGB error out of 255 | 15.98 | 3.05 |
| Secondary ink, mean absolute RGB error out of 255 | 23.00 | 12.80 |
| Repeating stripe signal error, RGB levels | 11.86 | 10.78 |
| Transition width error, pt | 100.35 | 99.84 |
| Overall strip error, RGB levels | 9.68 | 9.64 |

Both text roles, the repeating stripe signal and transition width improved in every comparison. The older peak-to-peak measure includes a broad color transition. That error fell from 7.81 to 7.51 levels overall but rose in seven comparisons. Mean face error stayed at 7.59. The ink comparison uses the two solid test squares. The Metal contrast check samples the face halfway between the squares. Glyph rasterization and moving backgrounds need separate checks.

The [desktop](../../../crates/glassloom/src/material.rs) and [browser](../../../ports/web/material.mjs) blur distances are 6.5, 7, 8, 11 and 13.5 logical pixels. The shader still samples 16 locations. A wider trial compromised the broad color transitions. Increasing Regular from 8 to 9 also crossed a mip boundary and exceeded the small-overlay upload budget. A 7.5 pt Thin setting reversed the order of Thin and Regular on Windows at 1×, measuring 10.56 and 10.50 pt. Both settings were rejected. The final light Regular transition on Metal remains 10.75 pt against SwiftUI’s 118.48 pt. Ultra Thin still shows visible stripes. This comparison stays partial.

## Replays

- [Mac](mac/light/states.json) and [Dark Aqua](mac/dark/states.json) cover 42 scripted key states in a hidden 2× Metal window on an Apple M2 Max.
- [Windows 11 ARM build 26300.10251](windows/states.json) covers 42 states with SendKeys at 96 DPI on D3D11 in UTM.
- [Ubuntu 26.10 ARM](ubuntu/states.json) covers 42 states with xdotool in Xvfb at 1× using Mesa software Vulkan in UTM.
- The extracted Web preview used Chromium 161 with WebGPU and WebGL 2 at 1× and 2×, 58 states per configuration. Firefox 162 and WebKit 27.2 ran 24 opaque states each. Playwright drove the chart and emulated media preferences. A preliminary Chromium WebGL 2 dark capture at 2× differed by one RGB level in a single antialiased corner pixel (32, 532) on the reduced-transparency swap. The complete ZIP replay passed the unchanged exact restoration check. This does not establish deterministic rasterization across repeated launches.

The 406 observations include explicit increased contrast, appearance swaps and solid fallbacks. Real preference transitions, physical touch, presentation timing and live rendering in Firefox and WebKit remain unverified here.

## Reproduce

Run from the repository root with the [measurement environment](../../../docs/integration.md) prepared. The first command checks the earlier archive. The second regrades the new captures against the same reference, then checks the changes against the earlier scores.

```sh
python3 scripts/verify-material-contrast.py
python3 scripts/verify-material-contrast.py --finish
python3 scripts/test_material_contrast.py
```

For a fresh capture follow the [platform commands](../material-contrast/README.md#repeat-the-checks), then run `python3 scripts/verify-material-contrast.py --finish --check mac target/material-metal`. Replace the platform and directory for Windows, Ubuntu or the extracted Web package. Use lowercase platform names. The check uses a temporary directory and preserves the recorded images.
