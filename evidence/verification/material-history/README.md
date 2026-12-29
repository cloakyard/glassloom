# Keeping glass and ink together during a background change

Glassloom 0.3, macOS 27.3.1 (26C91), December 29, 2026. [Rust](../../../crates/glassloom/src/adaptive_material.rs) and [Web](../../../ports/web/luminance.mjs) use the same three linear luminance limits. A new plate starts dark below 0.101. A light plate turns dark below 0.099. A dark plate stays dark until the mean reaches 0.103. Each control retains independent history.

## Two plates over changing artwork

The Rust test and the [browser replay](../../../site/scripts/test-material-history.mjs) use the following opaque sRGB backgrounds. Each row lists the left and right inputs in order.

| Step | Left | Right | Expected tones |
| --- | --- | --- | --- |
| Start | #575a5b | #565b54 | Dark, light |
| Move just inside the limits | #5a5b54 | #545a58 | Dark, light |
| Move just beyond the limits | #565c56 | #555a55 | Light, dark |
| Return to the starting artwork | #575a5b | #565b54 | Light, dark |
| Cross in reverse | #555a55 | #565c56 | Dark, light |

Both implementations repeated the last four steps 32 times, cleared the plates, then started again over swapped colors. Rust passed 260 active decisions plus both resets. An additional test checked each threshold and the two adjacent representable floats. The browser used real 2D canvas reads in Chromium 161, Firefox 162 and WebKit 27.2, with light and dark preferences. The [revised run](after.json) passed 3,024 decisions in total, including 1,560 near the thresholds. Moving both controls 120 times over an unchanged red and blue background in each run required zero additional artwork reads.

## Lifecycle regressions

| Observation across six browser runs | [Before](before.json) | [After](after.json) |
| --- | ---: | ---: |
| Lifted lens used a stale plate tone for drawing after its source was hidden | 6 | 0 |
| Callbacks delivered to a watcher registered with an already aborted signal | 18 | 0 |

The main document and its iframe kept separate settings. Repeating the same setting triggered no additional callback. Removing the plates restored the original attributes and respected a later host edit.

The [live surface replay](../../../site/scripts/test-adaptive-material.mjs) passed in Chromium with WebGPU and WebGL 2 using software rendering. Hiding, restoring and hiding the source again kept the shader and presentation callbacks in agreement on the first rendered update. It also checked document, surface and layer overrides, contrast, forced colors, opaque fallback and revocation. Input consisted of scripted canvas paints, layer changes and simulated browser preferences. These checks do not cover physical display latency, speech, device GPU performance or native mobile input.

## Partial artwork and missing samples

An equal-area sample needs a known color at every point. A single translucent point now clears that control's decision and restores its host appearance in both Rust and Web. Composite artwork against a known background before sampling when its intended color is available. A neighboring control keeps its own history. The first complete set after a gap starts at the 0.101 midpoint again.

On the same Mac, the [sample replay](../../../site/scripts/test-material-samples.mjs) changed one of 11 points at a time to red with alpha 0, 128 or 254 out of 255. Both initial tones and both host preferences were exercised. The Rust test used the same sRGB samples and separately rejected out-of-range and nonfinite channels. Web used real canvas reads in Chromium, Firefox and WebKit with light and dark preferences.

| Across six browser runs | [Before](samples-before.json) | [After](samples.json) |
| --- | ---: | ---: |
| Host appearance missed when one sample was incomplete | 792 of 792 | 0 of 792 |
| Wrong tone on returning to fully opaque gray near the midpoint | 396 of 396 | 0 of 396 |
| Obsolete provisional ink returned before the current plate was resolved | 6 of 6 | 0 of 6 |
| Canvas reads per run over 120 draws of unchanged fully transparent art | 120 | 1 |
| Fresh reads when an opaque painting replaced the transparent one | 1 | 1 |

The mounted Chromium replay also moved both plates across a hole in the painting and checked host styling, shader tone and presentation on software WebGPU and WebGL 2. These checks cover sampled pixels only. A small transparent detail between sample points can still go undetected. The read counts measure operations and do not establish presentation speed.

## Repeat

From the prepared checkout with site dependencies and Playwright browsers installed, run the following commands. The history and sample replays also accept an extracted Web module directory as its first argument.

```sh
cargo test --locked -p glassloom --lib adaptive_material
node site/scripts/test-material-history.mjs
node site/scripts/test-material-samples.mjs
node site/scripts/test-adaptive-material.mjs
node site/scripts/test-adaptive-reuse.mjs
node --test site/scripts/test-luminance-preview.mjs
```

For the earlier history replay, place `ports/web/luminance.mjs` from commit `e03525f30` in a separate folder. For the earlier sample replay, use commit `030beab08`. Pass the matching folder followed by `--before` to the corresponding script.
