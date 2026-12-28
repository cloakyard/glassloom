# Tablet label textures on a second press

A second press 555 ms after release used **one new foreground texture instead of four**. The dock now keeps its 600 × 88 and 634 × 88 grids together while the rim settles. Labels return to their original scale on the same frame as before. After the dock settles, it releases the larger texture.

| Second press after lift | New textures before → after | Retired before → after | Uploads in either build | Matching crops per pair |
| ---: | ---: | ---: | ---: | ---: |
| 310 ms | 2 → 1 | 2 → 1 | 85 | 40 |
| 555 ms | 4 → 1 | 4 → 1 | 134 | 51 |
| 700 ms | 4 → 2 | 4 → 2 | 148 | 51 |

Peak logical RGBA storage for these labels rose from 223,168 to 434,368 bytes. Idle storage stayed at 211,200 bytes. The renderer allows one spare per surface up to 256 KiB and skips it in WebGL low-memory recovery. At 700 ms, the first spare was already gone.

## Comparison

On December 28, 2026 we ran Chromium 161.0.8219.4 on an Apple M2 Max with macOS 27.3.1 (26C91). We tested WebGPU and WebGL 2 in light and dark appearances at 820 × 1180 CSS pixels and 2× scale. A Playwright touchscreen tap from Search to Listen followed the [first iPadOS 27.3 receipt trace](../../../search-apple/back/clock/one/replay.json). After lift we advanced the browser clock in 5 ms steps, dispatched a synthetic touch on Listen at the indicated time and cancelled it 60 ms later.

The [measurements](measurements.csv) pair each control with the same optics and input using texture reuse. We compared the original optics at `d412205b5` and `6078b2b0a`, then the revised optics at `e6b4d7689` with and without the changes in `6078b2b0a`. All **568 sampled overlays per optical configuration** matched within their pairs. This comparison isolates texture reuse. It does not compare the two optical designs.

The allocation probe counted WebGPU texture creation and destruction, WebGL storage definitions and deletions, and canvas uploads after the initial idle draw. For submitted frames we read the 700 × 150 pixel glass overlay at (460, 30) before presentation, sampling before lift, every 20 ms after lift and within 30 ms of the second press. Each CSV digest is the SHA-256 of a compact JSON array in sample order. Each row contains the rounded milliseconds from lift, nontransparent pixel count and SHA-256 of the RGBA bytes.

## Regression check

With the site dependencies and hardware acceleration available, run these checks from the repository root. The [runner](../../../../../../site/scripts/test-search-tablet.mjs) verifies texture identities, grid sizes, retirement and the final selection. Its console reports the six second presses per backend. The JSON reports keep the recorded [tap scores](../clock/README.md) separate. The additional pixel readback and allocation probe were used only for this comparison.

```sh
mkdir -p target
node site/scripts/test-search-tablet.mjs --tap-clock --hardware target/ink-webgpu.json
node site/scripts/test-search-tablet.mjs --tap-clock --webgl target/ink-webgl.json
```

The replay measures resource churn and sampled pixels. It leaves display latency, frame rate, driver memory and physical iPad touch response unverified.
