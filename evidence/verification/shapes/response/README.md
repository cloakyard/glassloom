# Default glass over a moving backdrop

The [comparison](results.json) checks the 76 × 72 pt Regular default shape over gray, plum and amber, and teal and cream. Each boundary moves through −40, −20, 0, 20, 40 and −40 pt. These are five changes per lens in each appearance and scale. All 360 changes in the later desktop and new Web captures responded to the correct part of the moving background. A repeat of the original desktop study exposes eight weak changes.

## How the check works

The earlier [board test](../../../../scripts/verify-shapes.py) checks the direction of the average RGB change and reports errors across the panels and compact lenses together. A lens that barely changes, or changes the wrong pixels, can keep that direction. The [new test](../../../../scripts/verify-default-motion.py) checks each transition separately. It registers the exposed backdrop, uses the independent SwiftUI mask, excludes the inner 2 pt rim and compares signed RGB changes at the same pixels. A 1× pixel covers four samples on the SwiftUI 2× grid.

For measured change A and SwiftUI change B, gain is the dot product A·B divided by B·B. A perfect response has gain 1. The measured change must be closer to B than to zero (gain above 0.5). Its distance from B must also be smaller than the error of a frozen image (relative RMS error below 1). Both tests use the entire vector of pixel changes. These checks only establish that the lens responds. Optical parity requires separate measurements. The restored interior must reproduce the initial pixels.

| Capture | Changes | Weak responses | Gain range | Highest relative RMS error |
| --- | ---: | ---: | ---: | ---: |
| Original Metal | 30 | 2 | 0.494–1.112 | 0.560 |
| Original Linux | 120 | 6 | 0.495–1.110 | 0.558 |
| Revised Metal | 30 | 0 | 0.639–1.104 | 0.420 |
| Revised Linux | 120 | 0 | 0.639–1.102 | 0.420 |
| Windows D3D11 | 30 | 0 | 0.637–1.102 | 0.420 |
| Web | 180 | 0 | 0.637–1.103 | 0.421 |

Every original miss was the first dark step, from −40 to −20 pt. For example, the Metal gray lens increased from 0.494 to 0.639 after the [capsule refraction change](../../../interaction/capsule-refraction/results.json).

## Captures and limits

- The [original](../../../interaction/shapes/dark/swiftui/conditions.json) and [repeated](../../../interaction/capsule-refraction/shapes/dark/swiftui/conditions.json) SwiftUI captures used macOS 27.2.1 (26B131), active 2× windows and standard accessibility preferences. The December 8 and 9 archives use scripted state changes on Metal and C key presses on Linux X11 and Wayland with llvmpipe at 1× and 2×. Each desktop study uses its own SwiftUI repeat. The Linux guest OS build was not recorded.
- [Windows Server 2022](../windows/environment.json) at 96 DPI used a foreground window and scripted C keys. Windows and Web use the original SwiftUI sequence. These desktop results regrade saved pixels. The [dark Windows rim](../windows/shapes-dark/results.json) remains above its separate target at 5.044 versus below 4.429.
- On December 29, 2026, [macOS 27.3.1 (26C91)](web/environment.json) ran Chromium 161 with software WebGPU, Firefox 162 with WebGL 2 and WebKit 27.2 with WebGPU. The manifest identifies the tested scripts by SHA-256. Simulated taps selected Wide, Tall, Wide, Compact and All nine. Across 48 isolated frames the minimum SwiftUI silhouette overlap was 96.58% and Wide returned exactly. The board exposed no accessible element. Tab (Option-Tab in WebKit) took focus from the corner comparison to the named slider. Home and ArrowRight changed the boundary. All 72 readings kept focus and the expected value. The first Firefox element captures included one extra row. The saved run aligns viewport crops to whole CSS pixels.

Continuous scrolling, physical touch, presentation timing and spoken feedback remain open. The [host accessibility observations](../README.md) describe the desktop boards.

## Reproduce

From the repository root with NumPy and Pillow installed, run the checks offline.

```sh
python3 scripts/verify-default-motion.py --check-recorded
python3 -m unittest scripts.test_default_motion scripts.test_shapes
```

With a built local site and Playwright engines, choose a new directory for a repeat.

```sh
SITE_URL=http://127.0.0.1:4321 node site/scripts/test-default-motion.mjs target/default-response
python3 scripts/verify-default-motion.py --web target/default-response
```
