# Moving toolbar rims

The lower edge of the dark toolbar is too bright when the coffee photo reaches 22 pt. On the two archived renderers, the lower arc's absolute error peaks at 28.69 and 28.86 out of 255. **These scenes informed the fit.** This regrade identifies where to inspect a new capture. It cannot close the independent moving-content check.

See [the current Metal and WGSL results](samples/README.md) for a separate test on macOS 27.3.1.

## What the existing average hides

The [original grader](../../../scripts/toolbar_motion.py) combines the inner 2 pt of the exposed rim with the adjacent 1 pt outside it. Here we separate the inner 2 pt and mirror the grader's upper highlight mask across each control's center to sample the lower arc. Both arcs exclude the toolbar join. Scores are mean absolute differences per sRGB channel against SwiftUI, on a 0–255 scale.

| Backdrop | Metal mixed rim | Inner 2 pt | Upper arc | Lower arc | Lower peak | WebGPU lower peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Light text | 8.256 | 5.505 | 4.668 | 4.889 | 8.749 | 8.960 |
| Dark text | 6.715 | 8.538 | 9.022 | 9.586 | 14.744 | 14.898 |
| Light photo | 9.349 | 11.083 | 11.103 | 11.123 | 22.565 | 22.519 |
| Dark photo | 8.245 | 10.903 | 10.584 | 13.210 | 28.693 | 28.861 |

At 22 pt in dark mode, the signed mean difference on that lower arc is +28.449 on Metal and +28.613 on WebGPU. The separate Metal shadow reduces exterior error from 0.542 to 0.263 over the sweep and leaves this peak unchanged. The measurements cannot identify a particular shader term.

The light photo's lower arc improved from 11.366 to 11.123 on Metal. Ten of 127 matched samples still got worse by more than one level. The largest increase was 1.271 at 12 pt. Counting those frames is diagnostic. The archived limits apply to averages over the full sweep.

## Reproduce

Run `python3 evidence/verification/moving-optics/compare.py` with NumPy and Pillow. The [script](compare.py) verifies the original regions and adjacent-step changes against each receipt before comparing the [split results](results.json). It reads lossless archives and never starts a window.

- [SwiftUI](../../interaction/content/) on macOS 27.2.1 (26B131), key windows at 2×, standard motion, contrast and transparency. A [script](../../../reference/groups/GroupMotion.swift) moved a rasterized page and Coffee 64 pt up and back beneath two 44 pt circles with an 8 pt gap, one point per request. Across both appearances there are 510 matched samples including four initial frames, and 500 adjacent pairs. Missing presentations stay excluded.
- [Original Metal](../../macos/metal-motion/environment.json) and [revised Metal](../../macos/metal-motion/color/environment.json) ran offscreen on a paravirtual device on macOS 26.7.3. The table uses the revised archive without the optional shadow.
- [WebGPU](../../web/motion/results.json) ran in Chromium 160.0.8195.19 on SwiftShader. These historical captures do not test current binaries, display timing, touch or button presses.

The [new moving samples](samples/README.md) use a second photo and a different page. They cover three materials and both appearances on a physical M2 Max. The [separate button study](../../interaction/apple-27/button-motion/rolloff/README.md) covers another geometry and grayscale content.
