# Adaptive button labels during a background change

A button could change from dark to light glass while its label stayed white until the GPU returned a new sample. With that read delayed, [96 of 144 labels](before.json) had at least one sampled text pixel below 4.5∶1. The [revised run](after.json) had **zero**. Each row below shows actual Chromium WebGPU buttons at Clear, Regular and Frosted strength.

| Before | During the same delay with the fix |
| --- | --- |
| ![White text disappearing on bright glass](before.png) | ![Dark lettering with a local backing over the split](after.png) |

## How it works

Enable [adaptive glass](../../../ports/web/README.md#adapt-glass-to-the-backdrop) with `setAdaptiveMaterial(true)` or a local override. Also pass the labels to `adaptiveForeground`, put `gl-legible` on each label and load `layout.css`. This combination uses the plate's current ink as soon as the glass changes. If a sampled cell under a word crosses the opposite tone threshold, the label gets a temporary solid backing. The [probe](../../../ports/web/luminance.mjs) reuses the existing 64 × 64 copy of the artwork. It reads no additional canvas or screen pixels.

The [foreground sampler](../../../ports/web/foreground.mjs) still gives the final say to a measurement of the rendered glass. A cache hit can apply immediately. A late read cannot override a newer provisional color during a reversal. The extra backing is deliberately conservative. It may appear briefly on frosted glass where the finished face alone has adequate contrast.

## What the test measured

On December 28, 2026 the [browser test](../../../site/scripts/measure-adaptive-motion.mjs) ran on macOS 27.3.1 (26C91), Apple M2 Max, Chromium 161.0.8219.4 and WebKit 27.2. Both browsers used WebGPU and WebGL 2 at 2×. Light appearance used a backdrop key for each position. Dark appearance repainted without keys. Three 160 × 48 CSS px `mountGlassButton` controls showed “Glass” at 17 px semibold over a [photo](../../../reference/groups/coffee.png) with opposing dark and light overlays. A scripted edge crossed the word in both directions. A Playwright mouse click activated the first button once after each replay.

The stationary [SwiftUI reference](../../interaction/luminance/apple/README.md) on iOS and iPadOS 27.3 used these dimensions and label for Clear and Regular. Its default text followed appearance on split backgrounds. The Web behavior here is opt-in. The Apple capture supplied no timing target for the moving edge.

**Delayed GPU result.** The script delayed delivery of a single foreground read through six stops. The GPU still painted the buttons. It compared each screenshot with the same frame with only the ink hidden, using the intersection of two opposite text masks to exclude antialiasing. Each run measured 105,192 fully covered glyph pixels across 144 labels. Label bounds were unchanged.

| Material | Pixels below 4.5∶1 before | Pixels below afterward | Lowest revised contrast |
| --- | ---: | ---: | ---: |
| Clear | 13,704 | 0 | 11.726∶1 |
| Regular | 23,376 | 0 | 13.347∶1 |
| Frosted | 23,376 | 0 | 10.411∶1 |

A local backing appeared in 72 of 144 revised observations. Every paint used one shared artwork read. After releasing the blocked result, both builds needed one replacement read. Neither produced more reads during the next five idle callbacks.

**Unblocked movement.** At one new position per animation callback, the Clear label showed an unsuitable ink or missing backing in 88 of 120 checks before the fix and zero afterward. The rapid test observes DOM state during callbacks. It does not measure displayed contrast, latency or refresh rate. The old result varied with scheduling, including 87 misses in another pass.

**Other checks.** The [foreground-only report](../../interaction/luminance/web/contrast.json) reproduced exactly except for the package identifier. All 240 stationary and 112 stopped label cases passed. Whole-panel color hints still missed 80 of 240 stationary cases. Fine details between grid samples, boxes beyond the 64 KiB read limit, other image scales, physical touch and mobile GPU presentation remain unverified.

## Reproduce

Use the site's dependencies and Playwright browsers. The first three commands check saved measurements and lifecycle behavior. For the paired capture use a GPU-enabled Mac. The isolated revision replaces only three Web modules in the earlier build.

```sh
python3 scripts/check-adaptive-motion.py
python3 scripts/check-apple-luminance-pixels.py
node site/scripts/test-foreground-history.mjs

work=$(mktemp -d)
mkdir "$work/source"
git archive de65a24a8 LICENSE ports/web shaders/glass.wgsl crates/glassloom/src/calibration.rs |
  tar -x -C "$work/source"
node "$work/source/ports/web/build.mjs" "$work/before"
git archive 2966c73bf ports/web/foreground.mjs ports/web/luminance.mjs ports/web/surface.mjs |
  tar -x -C "$work/source"
node "$work/source/ports/web/build.mjs" "$work/after"
node site/scripts/measure-adaptive-motion.mjs "$work/before" "$work/before.png" --baseline > "$work/before.json"
node site/scripts/measure-adaptive-motion.mjs "$work/after" "$work/after.png" > "$work/after.json"
```
