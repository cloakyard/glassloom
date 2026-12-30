# Web materials while painting is stopped

On December 30, 2026, the packaged Web surface `glassloom-23db107b5bb4811d` followed **140 browser preference changes** with zero calls to the app's backdrop key, painter, appearance, contrast, profile or state handlers while drawing was stopped. The protected label kept focus. On all 35 resumptions the first draw arrived without an extra application invalidation.

On `glassloom-f7635d37512fe8e2`, revoking artwork left the old palette in place after the browser switched to dark appearance. The [first failure in each browser](before.txt) shows a light Regular face at 234 with primary and secondary values 71 and 104. The expected dark face was 44, with ink values 233 and 168. The [surface](../../../ports/web/surface.mjs) now updates built-in solid materials independently of the drawing schedule. It retains the last presented application overrides. When the system has required high contrast since mount, an unread contrast callback keeps the stronger palette until a normal draw can query it.

## Coverage

The [test](../../../site/scripts/check-material-preferences.mjs) ran through Playwright on macOS 27.3.1 (26C91), Apple M2 Max. Each path used a fresh headless page, alternating black and white source frames, a focused standard Regular material and protected primary and secondary text. The [run log](results.txt) includes adapter identities.

| Browser | Paths | Media changes |
| --- | --- | ---: |
| Chromium 161.0.8219.4 | WebGPU and WebGL 2 on the M2 Max | 40 |
| Chromium 161.0.8219.4 | WebGPU and WebGL 2 with SwiftShader requested | 40 |
| Chromium 161.0.8219.4, WebKit 27.2, Firefox 162.0.1 | Opaque fallback | 60 |

Each path cycles through dark, dark with increased contrast, light with increased contrast, then normal light appearance in five states.

1. The app revokes the artwork.
2. The app suspends the surface.
3. The test dispatches canvas context loss and restoration events.
4. The app pins dark appearance and increased contrast before revoking artwork.
5. The source collapses to zero width.

The test waits for actual `MediaQueryList` change events after Playwright emulates each preference. It reads computed colors and checks the shared canvas is hidden, the adaptive tone has cleared and the application callbacks remain idle. After resumption a live surface must adapt to the source again. After teardown further media changes must leave the detached face untouched.

## Moving artwork

A second [moving backdrop replay](../material-motion/README.md) captured 128 WebGPU and 128 WebGL 2 screenshots on the M2 Max. Chromium emulated contrast, appearance and reduced transparency while the artwork moved. All 2,560 protected labels passed 4.5∶1. The [sampled minimum](apple/results.json) was 4.6299∶1 on live glass and 4.5823∶1 on a solid fallback. Counts and minima matched the [previous run](../material-handoff/apple/results.json).

These checks cover browser event delivery. macOS Settings changes, actual GPU loss, physical touch, live Firefox and WebKit rendering, and the [remaining SwiftUI optical differences](../material-contrast/README.md) are outside this run.

## Repeat

Run from the project root with the site dependencies and Playwright browsers installed. The second command requires an Apple silicon Mac. The last command regrades the archived moving frames.

```sh
node site/scripts/test-adaptive-material.mjs
node site/scripts/test-adaptive-material.mjs --apple-gpu
python3 scripts/verify-material-motion.py --apple-gpu --folder evidence/verification/material-preferences/apple
```
