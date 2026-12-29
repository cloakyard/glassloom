# Live Web shape masks

On December 30, 2026 we replayed [16 layouts](samples.json) from [SwiftUI](../../../reference/interaction/GlassShapeMasks.swift) on macOS 27.3.1 (26C91) with Xcode 27.3. ImageRenderer produced identical [1×](swiftui-1.png) and [2×](swiftui-2.png) reference files on two independent runs of each scale. The three columns show Ellipse, UnevenRoundedRectangle and ConcentricRectangle. These images measure **contour geometry**. The live glass response has its own test below.

The [browser test](../../../site/scripts/test-glass-shape-masks.mjs) mounts the package’s real shape layers on three HTML buttons. It starts with the standalone pipeline and requires an upgrade to the full shader when the shapes need it. Flat white glass over black isolates coverage. For each 160 × 160 pt cell we threshold gray at 128 and divide the intersection by the union of the two filled masks. The table gives the lowest overlap in any sample.

| Host | Ellipse | Uneven corners | Concentric |
| --- | ---: | ---: | ---: |
| [Chromium on M2 Max Metal](apple-gpu.json), WebGPU and WebGL 2 | 99.995% | 99.813% | 99.931% |
| [Chromium on SwiftShader](browser.json), WebGPU and WebGL 2 | 99.995% | 99.813% | 99.931% |
| [Opaque CSS](browser.json), Chromium, Firefox and WebKit | 99.414% | 99.584% | 99.694% |

The Metal [1× light](metal-1.png) and [2× dark](metal-2.png) captures each matched between the two graphics APIs byte for byte. The test requires at least 99.8% live overlap for ellipses and concentric corners, 99.7% for uneven corners and 99% for opaque shapes. The 14 profiles of `glassloom-46f9f90a4b18f93a` produced 672 comparisons. Each returned to the original pixels on the final layout.

All 86 checksums in the 499,963-byte development ZIP passed. The 75 files under `glassloom-46f9f90a4b18f93a` matched the tested package byte for byte. Repeating the Apple GPU run from the extracted ZIP reproduced the hardware report and both saved coverage images exactly. ZIP SHA-256 was `e1334ed522ad50a5a94a20f78ef2426be0f3dbd1cdb18dd7d0204f221edf1317`.

## What changed

- A 144 × 12 pt ellipse and its vertical counterpart now follow the curved silhouette instead of a capsule. The gradient of the ellipse determines the normal and the coverage at its edge.
- The four physical corner radii occupy unused group fields in an individual lens. A 90 pt circular corner can pass the midpoint of a 120 pt tile. When adjacent radii collide, SwiftUI limited individual corners. CSS instead shrank all four together. Resolving the requested radii before assigning CSS improved the worst opaque overlap from 93.133% to 99.584%.
- A concentric child uses the larger of each pair of adjacent margins. The [container API](../../../ports/web/canvas.mjs) now exposes those four values and honors a minimum radius. The samples cover mirrored layouts and seven intermediate frames with changing insets, sizes and radii. ContainerRelativeShape keeps its original smallest-gap rule.

## Input and optics

Each browser profile received three keyboard activations with visible focus, three simulated taps and eight mouse clicks across the face and clipped corners. The replay resolved buttons through their accessible names. All 196 activations and background clicks reached the expected target. Separate checks rejected mixed shape definitions, invalid radii and unsupported group and bevel combinations.

The live pass moved striped artwork by 8 CSS pixels under each lens and measured mean absolute grayscale change in the central 64 × 36 pt region. Each Clear lens responded more than Regular, and each Regular lens more than Frosted. This checks that the surface updates with the artwork. The separate [M2 Max moving-content study](../../web/hardware/motion/results.json) reproduced the prior RGB fingerprints for ordinary scrolling and overlapping lenses.

These runs used explicit host frames. Automatic operating-system window radii, native animation timing, spoken labels, physical mobile input and an optical comparison with native glass at extreme aspect ratios remain unverified. CSS fallback uses circular corners at continuous shoulders. Larger continuous corners remain bounded by the short half-axis.

## Reproduce

Use the repository’s Playwright browsers and pass the versioned directory printed by the builder. The second browser command requires a Mac with Apple Silicon.

```sh
out=$(mktemp -d)
module=$(node ports/web/build.mjs "$out/preview")
node site/scripts/test-glass-shape-masks.mjs "$out/preview/$module" "$out/browser"
node site/scripts/test-glass-shape-masks.mjs "$out/preview/$module" "$out/metal" --apple-gpu
node site/scripts/test-canvas-contours.mjs "$out/preview/$module"
python3 scripts/shaders.py --check
python3 scripts/check_wgsl.py --web-capsules
python3 scripts/verify-web-buttons.py "$out/buttons" --apple-gpu
```

To refresh the SwiftUI masks independently, pass the new reference directory as the third argument.

```sh
mkdir "$out/reference"
xcrun swiftc -parse-as-library reference/interaction/GlassShapeMasks.swift -o "$out/capture"
"$out/capture" "$out/reference"
node site/scripts/test-glass-shape-masks.mjs "$out/preview/$module" "$out/fresh" "$out/reference"
```
