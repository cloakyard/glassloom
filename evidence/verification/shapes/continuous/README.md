# Web default glass during a continuous backdrop sweep

The [12 runs](results.json) cover light and dark appearance at 1× and 2× in Chromium 161 (software WebGPU), Firefox 162 (WebGL 2) and WebKit 27.2 (WebGPU). Playwright ran headless on [macOS 27.3.1, build 26C91](environment.json) on December 29, 2026. The bundle hashes match the [settled board study](../response/README.md).

The [capture](../../../../site/scripts/test-default-sweep.mjs) taps All nine, follows the corner control with Tab (Option-Tab on WebKit) and presses Home. The focused range control advances by one native step and receives a synthetic input event per animation callback. The three boundaries move from −40 to +40 CSS px in 5 px steps and back. Each JSON trace records 33 callback timestamps, positions and SHA-256 hashes of the complete RGBA canvas. The corresponding PNG contains eight rows per frame, ordered by the trace. Only these rows can be regraded offline.

- All 192 matching outbound and return positions had identical full-canvas hashes. Exposed boundaries followed the target position and the lower stationary row stayed constant.
- All 1,152 changes across the three compact Regular lenses projected in the expected direction on the SwiftUI end-to-end change. This uses the interior at y = 154, 172 and 190. The five shared positions differed from the settled Web rows by at most one RGB level. The worst mean absolute difference between engines for any frame across sampled rows was 0.0166 levels out of 255.
- Every fourth Web sample aligns by position with each of the [two SwiftUI sweeps](../../../interaction/shapes/motion/mac/light/swiftui/timeline.json) on macOS 27.2.1 (26B131), driven by scripted steps. All 576 centerline change comparisons passed both [response checks](../response/README.md). Minimum gain was 0.721 and maximum relative RMS error was 0.341 rounded up. The three-row forward comparison against the five SwiftUI stills had minimum gain 0.695 and maximum relative RMS error 0.549.

These checks cover horizontal backdrop motion in the live shader. Readback affects timing. The tests leave browser page scrolling, touch inertia, presentation cadence, optical parity and device performance unverified.

Run offline from the repository root with NumPy and Pillow. For a fresh capture, use a built site, installed Playwright engines and a new directory.

```sh
python3 scripts/verify-default-sweep.py --check-recorded
python3 -m unittest scripts.test_default_sweep scripts.test_default_motion
SITE_URL=http://127.0.0.1:4321 node site/scripts/test-default-sweep.mjs target/new-sweep
python3 scripts/verify-default-sweep.py target/new-sweep
```
