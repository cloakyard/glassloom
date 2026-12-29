# Why the compact dark rim remains open

Keep the shared renderer unchanged. In this study both alternatives beat the [Windows ARM circular comparison](../windows-arm/README.md) on the inside of the compact gray lens. The first increased the error just outside the lens. The second lost its exterior improvement when restricted to the existing one-point Metal padding and made the inner reflection less accurate during changes.

## What the test measures

The [original SwiftUI board](../../../interaction/shapes/dark/swiftui/conditions.json) ran at 2× on macOS 27.2.1 (26B131), in a key window with standard motion, contrast and transparency. The [independent white mask](../../../interaction/shapes/dark/swiftui/mask.png) defines each side of the two-point boundary. The [Windows ARM replay](../windows-arm/README.md) established that its compact dark rim matched the Windows Server and Linux X11 rasters exactly. The 1× WebGPU baseline here agrees with the Windows ARM pixels to within one level on both sides of that boundary.

A 1× pixel supplies the same color to four reference samples. Even averaging SwiftUI itself to 1× and rounding gives **4.925** levels of inner rim error, above the **4.422** circular comparison. With advance knowledge of the mask, the best per-channel median at each pixel could reach 3.031. That number describes the measurement floor and is never used to draw the glass.

The [browser capture](capture.mjs) ran on December 30, 2026, on macOS 27.3.1 (26C91) in Chromium 161.0.8219.4. Playwright stepped the underlying artwork through five positions and returned to the first. The board uses the Web package’s real default glass layer and explicit continuous panels. The bottom row stays live, so the solid reference row is excluded from the static comparison. No pointer or touch input was involved.

## Results

Each entry is a mean absolute RGB difference on a 0–255 scale. The [verifier](verify.py) reports the interior, the inner rim, the outside band and the two bands combined. The five positions exclude the duplicate return. The five changes compare successive signed RGB differences, including the return. These are settled frames. They cannot establish timing or physical inertia.

| Compact gray lens at 1× | Baseline | Wider reflection | Directional shadow |
| --- | ---: | ---: | ---: |
| Static interior | 0.666 | 0.666 | 0.666 |
| Static inner rim | 5.044 | 4.321 | 4.366 |
| Static outside | 5.791 | 6.338 | 5.781 |
| Static combined | 5.427 | 5.354 | 5.091 |
| Five positions, inner rim | 11.535 | 11.191 | 11.386 |
| Five positions, outside | 6.529 | 6.417 | 6.200 |
| Five changes, inner rim | 11.561 | 11.367 | 11.618 |
| Five changes, outside | 4.179 | 3.946 | 4.107 |

- **Wider reflection** spreads the crest toward the shoulders on coarse, dark, nearly neutral lenses. A luminance difference between the face and the unrefracted backdrop limits the increase in coverage. All five gray poses improved individually. The plum-to-amber lens and all nine interiors stayed identical. The outer change error on teal-to-cream rose slightly from 4.1099 to 4.1106. WebGPU and WebGL 2 already sample the unrefracted backdrop. Porting this approach directly to Metal would require another read.
- **Directional shadow** estimates local contrast using the existing broad sample and adds a weak downward shadow. Under a [one-point bounding box](../../../../patches/gpui-0.2.2-glass-group-shadow.patch) simulation the exterior score rose to 5.855. The simulation replaces changes outside that rectangle with the original frame. A shipping solution must respect every renderer’s write bounds and preserve the moving reflection.

The [capture record](capture.json) contains hashes of the images. The first experiment matched the unmodified package byte for byte in light appearance at 1× and both appearances at 2×. WebGPU and WebGL 2 matched at dark 1× across the [baseline](base/curves.png) and [candidate](candidate/curves.png) frames. The [shadow experiment](shadow/curves.png) ran on WebGPU alone. The 21 dark 1× frames are archived. Other conditions keep hashes only. The [separate SwiftUI motion recording](../../../interaction/shapes/motion/mac/dark/swiftui/timeline.json) samples a horizontal cut through the compact centers. That cut was unchanged by the first experiment. Both variants are calibration trials on the same board. Neither has passed native GPU or held-out content validation.

## Repeat

Run the offline check from the repository root with NumPy and Pillow.

```sh
study=evidence/verification/shapes/coarse-rim
python3 "$study/verify.py"
```

For a fresh experiment use Chromium, the repository’s Playwright and Naga versions, and the extracted [preview](../../../performance/control-usage/README.md#web) from `bd30a2c43` with module `glassloom-0739c9e97c467abf`. Set `GLASSLOOM_WEB_PACKAGE` to its glassloom-web folder. The [preparation script](prepare.py) reads the original WGSL, verifies its digest and writes experimental shaders only to the chosen output directory.

```sh
out=target/compact-rim-test
python3 "$study/prepare.py" "$out"
node "$study/capture.mjs" "$out"
python3 "$study/verify.py" "$out"
```
