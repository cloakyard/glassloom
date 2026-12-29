# Inheriting a contour and selecting a stroke

An inset circle became a capsule in a wide child frame. A dashed curve could be painted through a clip, but an agent querying its position could only find the fill beneath it. The [canvas module](../../../ports/web/canvas.mjs) now inherits the nearest container during drawing. It keeps the original line, pen, dash phase, transform and clip for strokes with an ID.

The [SwiftUI scene](../../../reference/interaction/ShapeParity.swift) ran offscreen with ImageRenderer on macOS 27.3.1 (26C91), Apple M2 Max, Xcode 27.3 on December 29, 2026. The [native conditions and stroke probes](swiftui/input.json) record standard contrast and normal transparency and motion. No native window took focus. The [Web replay](../../../site/scripts/test-canvas-contours.mjs) ran in Chromium 161, Firefox 162 and WebKit 27.2. Each engine used light appearance at 1× and dark appearance with reduced motion at 2× in both layout directions. The 160 × 128 pt reference and CSS drawing had matching output dimensions. The canvas rendered internally at 4×.

## What changed

The [earlier replay](before.json) uses the API from `6cc8febdf`. The closest available rounded rectangle used radius 64 for a circle and 38 for unequal corners. It used an explicit nested container and a solid stroke under the same transform. The [new replay](after.json) uses the API at `6bc079460`. Each number below is the **minimum** intersection over union of pixels with alpha of at least 128, across 36 images per row.

| Geometry | Earlier | Current |
| --- | ---: | ---: |
| Circular rounded rectangle | 99.810% | 99.810% |
| Continuous rounded rectangle | 99.762% | 99.762% |
| Capsule | 99.647% | 99.647% |
| Circle | 71.831% | 99.853% |
| Unequal corners, mirrored for reading direction | 94.906% | 99.701% |
| Nearest nested container | 99.966% | 99.966% |
| Stroke under an elliptical clip | 76.032% | 97.808% |

All 252 masks passed. The test requires at least 99.5% at 1× and 99.8% at 2× for containers, and 97% at 1× and 98.5% at 2× for strokes. Each container uses three asymmetric inset combinations. A reversal and immediate return produced 252 byte-identical PNGs. These are discrete redraws. They do not measure cadence or spring behavior.

## Input and edge cases

- All 9,216 stroke hit queries matched SwiftUI's `Path.strokedPath` and `contains` with no tolerance. The prior API missed 816. The tests cover butt, round and square caps, miter, round and bevel joins, two dash patterns with different phases, a cubic bend, shear, unequal scale and a horizontal reflection. They mutate the original path and dash array after painting to check that older hits remain stable.
- Of 55,296 filled-shape queries, 54,896 matched the directly sampled native pixel. The remaining 400 landed between native pixels with different coverage. Each agreed with at least one of the four pixels touching that coordinate. The reports list those separately under `edges`. Any disagreement with all four fails. The earlier geometry had 1,683 such failures.
- Playwright drove 168 mouse clicks, 168 simulated taps and 84 Enter activations. Pointer-down selected a visible contour and missed outside it. A named HTML button queried the same interior location, updated the output and retained keyboard focus. The drawing itself had an image role and an accessible name. Additional browser checks cover overlapping fills and strokes, clipped scopes, restoring a parent after an exception, redraw after removal and disposal.

The existing [Paths showcase](../../../site/src/pages/showcase/paths.astro) also [passed its 12 combinations](showcase.json) of three browsers, two appearances and two scales. The [showcase test](../../../site/scripts/test-paths.mjs) exercised fill rules, overlapping fills, clipping, keyboard alternatives and touch after reducing the viewport width. The Chromium 1× runs also moved a lens with the slider using SwiftShader.

The direction test mirrors named corners and leading and trailing insets. The stroke scene reflects its transform explicitly. The comparison covers a circle, a circular capsule and rounded rectangles with radii up to half the short edge. Extremely tight unequal corners, arbitrary path effects, physical pen and touch timing and screen reader speech remain open.

## Reproduce

With the site's dependencies and Playwright browsers installed, run from the checkout root. The first command uses the saved SwiftUI images. The next two use fresh offscreen captures and need Xcode. For a packaged run, replace `ports/web` with the extracted directory containing `canvas.mjs`.

```sh
node site/scripts/test-canvas-contours.mjs
scripts/capture-shape-parity target/shape-reference
node site/scripts/test-canvas-contours.mjs ports/web target/shape-reference
```

To replay the previous limitations, use a separate directory and keep the comparison report.

```sh
mkdir target/shape-old
git show 6cc8febdf:ports/web/canvas.mjs > target/shape-old/canvas.mjs
node site/scripts/test-canvas-contours.mjs target/shape-old --baseline > target/shape-old.json
```
