# Moving a mouse lens across tabs and pickers

A raised mouse lens tints a whole destination. Moving within that destination changes the optical magnification continuously, while the underlying lettering stays in place. The [shared dock](../../../ports/web/dock-lens.mjs) now retains that artwork until the tinted region changes. During pickup and landing the resting highlight still tracks the grip. Touch and pen continue to tint only the part under their moving lens.

## Results

On December 30, 2026 we replayed the same input on `7cf524d62` and the `glassloom-54392c512faf6791` Web build. Both ran on macOS 27.3.1 (26C91), ARM64. The [test](../../../site/scripts/test-dock-pointer-work.mjs) sends synthetic mouse presses, holds, two reversals and a release through the public controls. It advances the animation clock in 1/120 s steps during travel. The page is 820 × 820 CSS pixels at 2× with a 1.125× transform.

| Work during 96 moves per replay | Before | After |
| --- | ---: | ---: |
| Extra face measurements by the plate | 96 | 0 |
| Plate repaints, adjoining destinations | 96 | 6 |
| Plate repaints, 11.5 px gaps and custom spread | 96 | 12 |

The [24 layout runs](paired.jsonl) covered tabs and dock pickers in Chromium 161, Firefox 162 and WebKit 27.2. Each ran left to right in Light and right to left in Dark. The renderer still measures the moving lens. The plate skipped 2,304 additional face reads and repainted 216 times across 2,304 moves. All 2,592 samples matched the old artwork fingerprints, lens bounds, magnification and opacity. This includes pickup, a palette change and restoration during a hold, and release. Every sweep committed the third destination once.

In [eight Chromium WebGL 2 runs](paired-webgl.jsonl), SwiftShader uploaded the foreground canvas 72 times during 768 moves, down from 768 uploads. The test counts actual `texImage2D` and `texSubImage2D` calls with that canvas as their source. All 864 full-canvas readback fingerprints matched the baseline. The lens continued moving and changing magnification on frames with reused artwork.

These counts describe work per gesture. The manual clock does not measure frame rate, physical trackpad latency, WebGPU traffic or device fidelity. The pixel checks compare 32-bit fingerprints. The ordinary browser run reads Canvas 2D artwork and the optional WebGL run reads the composite over blue and yellow stripes.

## Replay

After installing the site's dependencies and Playwright browsers, run from the repository root. The first two commands compare with a local copy of the old Web modules. Pass a versioned module directory in place of `ports/web` for a package run.

```sh
base=$(mktemp -d)
git archive 7cf524d62 ports/web | tar -x -C "$base"
node site/scripts/test-dock-pointer-work.mjs ports/web "$base/ports/web"
node site/scripts/test-dock-pointer-work.mjs ports/web "$base/ports/web" --webgl
```

Omit the reference directory to enforce the work and interaction checks without a prior build.
