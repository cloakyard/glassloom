# How much texture passes through a menu?

Moving a striped image seven points changed the Glassloom menu face by **33.86 RGB codes in light mode and 21.58 in dark mode**. The same move changed SwiftUI by 14.48 and 7.05 codes. Glassloom still shows too much of the stripe change. Increasing frost alone did not close this gap.

The [solid-color measurements](../palette/README.md) also hold up over detailed backgrounds. On macOS 27.3.1 (26C91) at 2× the revised captions, disabled commands, dividers, chevrons and outside contour reduced whole-panel error from SwiftUI on all eight textured comparisons. Measured separately, the inner two-point rim regressed slightly. A blank strip of glass between the text and the arrows showed the same error before and after.

| Mean absolute RGB error | Light before → after | Dark before → after |
| --- | ---: | ---: |
| Stripes | 16.36 → 15.12 | 9.57 → 9.04 |
| Stripes shifted 7 pt | 15.67 → 14.42 | 9.69 → 9.19 |
| Coffee photograph | 13.71 → 12.67 | 10.54 → 9.92 |
| Raster text | 15.02 → 13.55 | 9.40 → 8.69 |
| Mean panel | 15.19 → 13.94 | 9.80 → 9.21 |
| Mean inner rim | 18.37 → 18.44 | 15.45 → 15.49 |

## Why the default stayed at 1

The [profile trials](results.json) changed only `menu.frost.scale`. Each number below measures the color change between two **settled** stripe positions inside a 12 × 114 pt strip. The test measures spatial response. It cannot establish frame pacing or the timing of a moving edge.

| Menu | Light | Dark |
| --- | ---: | ---: |
| SwiftUI | 14.48 | 7.05 |
| Glassloom before and after, 1× | 33.86 | 21.58 |
| 1.25× frost | 33.05 | 20.61 |
| 1.5× frost | 33.60 | 21.14 |
| 2× frost | 34.80 | 23.04 |

The 1.25× trial lowered dark photograph error on the blank strip from 9.20 to 8.16 but raised dark text error from 5.89 to 6.37. Doubling frost raised stripe response in both appearances. The next comparison should isolate the sampling pattern and the contribution of the backing before changing a shared setting.

## Verification

Run `python3 evidence/verification/menu-native/textures/verify.py` with NumPy and Pillow. The [check](verify.py) recomputes all panel, rim, corner and face measurements from the [light](light.rgb.xz) and [dark](dark.rgb.xz) crops. Each file stores 30 unconverted 314 × 330 RGB tiles in run order, with stripes, shifted stripes, coffee, text and a repeat of stripes for each run. The original closed and dismissed frames were checked during capture. Only the open panels and the host measurements are archived.

To repeat a live pair on a Mac at 2× with standard motion, contrast and transparency, run `scripts/compare-menu --textures --keyboard-navigation`. The script restores the original Keyboard Navigation value. The [grader](../../../../scripts/verify-menu-textures.py) measures the bare host against the source artwork in sRGB. It keeps the recorded RGB values for comparing both panels. Each Escape restored the closed crop exactly. Every repeat matched the original stripes. No command fired in any of the 12 runs.

For a full comparison, use one SwiftUI reference, the baseline probe from `2de405779` with the corrected recorder, and the current probe. Save each theme under `light/` and `dark/` in the capture directory using the subdirectories `swiftui/`, `before/` and `gpui/`. Repeat with a [calibration file](../../../../docs/integration.md#tune-glass-by-appearance) for each of 1.25, 1.5 and 2.0. Use `--calibration FILE` and retain the probe's standard error as `probe.log` next to each `gpui/` directory. Place these runs under `1.25/light/`, `1.25/dark/` and the corresponding paths for the other values. Run `verify.py --capture DIR` to regrade the source images.
