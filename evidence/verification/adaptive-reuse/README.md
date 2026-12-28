# Reusing adaptive glass measurements

When only a lens changes during a press, the glass can move while its control and label stay still. The [material sampler](../../../ports/web/luminance.mjs) now reuses the plate tone if the artwork, clipped bounds and frame size are unchanged. A provisional label decision also requires the same grid cells and plate tone. Repainting the artwork or providing no backdrop key forces a fresh sample. No new developer setting is required.

The [foreground sampler](../../../ports/web/foreground.mjs) now inspects identical text rectangles once per transfer. Two labels on the same gray can keep different colors when either color has adequate contrast. Each label restores its own original style on teardown.

## Measured work

The [replay](../../../site/scripts/test-adaptive-reuse.mjs) counts CPU visits to pixels by observing the alpha byte. It ran on December 28, 2026 under Node 26.15.1 on macOS 27.3.1 (26C91), Apple M2 Max. The [baseline](before.json) came from the extracted Web package `glassloom-b77a07a4ea50d1fb`. The [revised counts](after.json) matched in source and in the isolated Web build `glassloom-26fd57022ccdd219`.

| Workload | Before | After |
| --- | ---: | ---: |
| Three fixed plates and labels, 120 draws on one painting | 30,960 | 258 |
| First plate and label moving by 9 px each draw, same painting | 30,960 | 14,895 |
| Three fixed plates and labels, 120 draws without a key | 30,960 | 30,960 |
| Three stacked labels, 24 packed RGBA transfers | 62,208 | 20,736 |
| Three stacked labels, 24 aligned BGRA transfers | 62,208 | 20,736 |

The first three rows request a provisional decision for each label on every draw. Actual applications may request fewer decisions when final glass samples are already available. The two keyed runs still read the artwork canvas once each. The unkeyed run still reads once on every draw. The text runs include transparent and split backgrounds. These counts measure work inside the samplers. They do not establish frame rate, energy use or end-to-end latency.

## Image and interaction checks

The [moving photo test](../../../site/scripts/measure-adaptive-motion.mjs) drove Clear, Regular and Frosted buttons on WebGPU and WebGL 2 in Chromium 161.0.8219.4 and WebKit 27.2 on the same Mac. It used the Apple GPU, scripted background changes, a delayed GPU result and Playwright mouse clicks at 2×. [All 144 labels](motion.json) passed 4.5∶1 across 105,192 sampled text pixels. All 120 rapid Clear changes passed. The results matched the [previous package](../slider-web/package/adaptive-motion.json) apart from the module identifier.

The Chromium adaptive material tests also passed on WebGPU and WebGL 2 with SwiftShader requested. They exercised geometry changes, opt-out, increased contrast and restoration. Mobile hardware, fine detail between grid cells and presentation timing remain unverified.

## Repeat

Run the following from the repository root with the [browser dependencies](../../../docs/agent-inspection.md#first-replay) installed. The photo replay needs a Mac with Apple GPU access.

```sh
node site/scripts/test-adaptive-reuse.mjs
node --test site/scripts/test-foreground-history.mjs
node site/scripts/test-adaptive-material.mjs
out="$(mktemp -d)"
node ports/web/build.mjs "$out/web"
node site/scripts/test-adaptive-reuse.mjs "$out/web"/glassloom-*
node site/scripts/measure-adaptive-motion.mjs "$out/web" > "$out/motion.json"
```

To reproduce the earlier counts, pass the baseline module directory to the first command and append `--baseline`.
