# Replacing a Web material during a drag

When the browser switches to dark appearance, an app can replace its panels from the same media query listener. The outgoing row can remain visible during its exit animation. It no longer receives frames from the surface. Previously that row kept the previous palette, even after the new glass appeared.

| Chromium on Metal after switching to dark appearance | Top row leaving, bottom row entering |
| --- | --- |
| Before | ![The top row stays light while the bottom row goes dark](before.png) |
| After | ![Both rows use dark appearance while the center plate keeps focus](after.png) |

[Surface replacement](../../../../ports/web/surface.mjs) now checks the browser’s current color scheme and contrast immediately before covering either row. It reuses the last presented app overrides. No backdrop painter, profile, appearance, contrast or state callback ran synchronously during replacement.

## Results

On December 30, 2026, the [replay](../../../../site/scripts/check-material-preferences.mjs) held the Regular plate, moved the pointer onto the second row, then changed preferences during capture. It cycled through dark, dark with increased contrast, light with increased contrast and normal light. A second cycle pinned the application to dark appearance and increased contrast. Mouse input ended in a release and touch ended in a cancellation. Both kept focus and capture through the row changes.

| macOS 27.3.1 (26C91), Apple M2 Max | Mouse replacements | Touch replacements |
| --- | ---: | ---: |
| Chromium 161.0.8219.4, WebGPU and WebGL 2 on Metal | 16 | 16 |
| Chromium, WebGPU and WebGL 2 with SwiftShader requested | 16 | 16 |
| Chromium, opaque | 8 | 8 |
| Firefox 162.0.1 and WebKit 27.2, opaque | 16 | 0 |

All 96 replacements passed. The test checks computed face, primary and protected secondary colors for all five thicknesses on both rows in the listener. It then checks the retiring row again after two animation callbacks and samples the visible face of each plate in a screenshot. All 480 sampled pixels matched the expected solid colors. The new row resumed adaptive rendering on every live path.

The [earlier build](before.txt) missed all 48 automatic switches. A diagnostic copy of the test asserted the preceding palette on each affected switch, so it could finish every cycle. Each stale line records the requested appearance and contrast followed by five face/primary/secondary gray triples. The outgoing Regular face stayed at 234 instead of 44 when switching from light to dark. The [updated build](after.txt) matched the current palette. Both builds preserved all 48 pinned overrides.

Playwright emulated browser preferences and routed mouse input. Chromium also routed touch through its debugging protocol. These runs leave physical touch, OS Settings delivery, Firefox and WebKit hardware rendering, frame timing and [transition widths](../../material-contrast/README.md) open.

## Repeat

From the repository root, install the site dependencies and Playwright browsers. The first command exercises opaque and software rendering. The second requires an Apple silicon Mac. Set `GLASSLOOM_WEB_PACKAGE` to an extracted preview directory to use the package in place of a local build.

```sh
node site/scripts/test-adaptive-material.mjs
node site/scripts/test-adaptive-material.mjs --apple-gpu
python3 evidence/verification/material-preferences/replacement/verify.py
```

The last command uses Pillow to recheck the five visible faces in each saved Chromium WebGPU image and the path totals in both logs.
