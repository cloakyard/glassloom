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

## Where the Windows error comes from

The [sampling study](sampling.py) reuses the macOS SwiftUI frames above and the [Windows 11 ARM keyboard replay](../windows-arm/README.md) at 96 DPI. **Keep the original 2× comparison open.** Just 140 Windows pixels span the silhouette. Of the 1,716 native samples inside the compact dark gray rim, 276 share such a pixel with the exterior.

| Native samples inside the rim | Continuous error | Circular error | Contribution to the difference |
| --- | ---: | ---: | ---: |
| 276 sharing pixels with the exterior | 13.978 | 9.843 | +0.665 |
| Remaining 1,440 | 3.332 | 3.382 | −0.042 |
| All 1,716 | 5.044 | 4.422 | +0.623 |

The [recorded scores](sampling.json) compare each Windows pixel with the four original samples and with two estimates of the displayed area. The estimates average all four SwiftUI samples in either sRGB or linear light, then measure error in sRGB without integer rounding. Each band retains its original sample count. Resolve each pose before computing signed changes. Shifting the Windows image one whole pixel makes all three combined boundary scores worse for the static gray lens, five positions and five changes.

| All 140 shared pixels, both sides, static dark gray | Native | Area in sRGB | Area in linear light |
| --- | ---: | ---: | ---: |
| Windows continuous | 15.676 | 3.410 | 3.071 |
| Windows circular | 17.595 | 10.186 | 8.982 |
| WebGPU baseline | 15.676 | 3.410 | 3.071 |
| WebGPU wider reflection | 16.088 | 5.752 | 4.578 |
| WebGPU directional shadow | 15.931 | 5.462 | 4.495 |

Across two sizes, three backgrounds and two appearances, continuous wins on both bands combined in all 12 static comparisons and all 12 five-position averages. On the native grid it wins only seven of 12 five-change averages. Even after averaging in either color space, the compact dark plum and amber inner rims still lose on static frames. A single gray screenshot cannot establish parity.

### Limits of local corrections

For each editable pixel, choose the integer median of the target samples independently in each channel. This minimizes absolute error with perfect knowledge of the reference. All other pixels keep the existing continuous color.

- Editing every rim pixel that avoids the exterior can only reach **4.532**, even allowing changes to the interior. Editing only pixels wholly in the rim reaches **4.591**.
- Freeze pixels touching the interior. Require each edited channel to remain at least as close to the sRGB area mean as before. Clamping each median to this allowed interval gives **4.450**.
- Freeze the interior and edit only pixels at least half covered by the rim. To keep total exterior error from increasing, the new inner sum must be at least the minimum combined sum minus the existing exterior sum. Dividing by the inner channel count gives a lower bound of **4.515**. Allowing edits to pixels with just one rim sample lowers this bound to **4.145**. The bound alone cannot establish that a shader can achieve it.

The next candidate should account for coverage even where three of four samples lie outside. Check the exterior and the signed changes independently, including on unseen backdrops. These calculations run offline and add no renderer reads or passes. The captures do not establish native 1× SwiftUI output, physical display quality or frame timing.

### Can fractional coverage alone fix the dark rim?

The [endpoint study](coverage.json) reproduced the Windows dark gray tile exactly at rest and within one RGB level across six artwork shifts. Chromium 161.0.8219.4 ran WebGPU on SwiftShader under macOS 27.3.1. Playwright changed the artwork without pointer or keyboard input. The [probe](../../../../scripts/verify-default-coverage.py) used temporary shader copies to capture the uncovered and fully lit values of every partially covered pixel.

Even if each color channel could choose its own value between those endpoints, preserving the total exterior error leaves at least **22,764** absolute error units inside. The circular comparison scores **22,762** across the same 5,148 channels. This two-unit difference only bounds that static frame with those endpoints. It does not predict another GPU or a different reflection model.

| Method | Static inner rim | Static exterior | Inner rim during changes |
| --- | ---: | ---: | ---: |
| Current 1× | 5.044 | 5.791 | 11.561 |
| Render at 2× and average sRGB | 5.566 | 5.211 | 11.462 |
| Render at 2× and average in linear light | 5.390 | 5.431 | 11.427 |

Both 2× methods lowered the exterior error and worsened the static inner rim. Changes to reflected light and the outer shadow need a separate comparison on the same board and on new artwork. The production shader and the original native acceptance check are unchanged.

To repeat with a fresh extracted Web package, set `GLASSLOOM_WEB_PACKAGE` to its `glassloom-web` directory and use the following commands from the repository root. Use a new output directory each time.

```sh
python3 scripts/verify-default-coverage.py --capture target/coverage-study
python3 scripts/verify-default-coverage.py --replay target/coverage-study
```

### Can changing only the 140 shared pixels work?

**No, if the exterior must stay at least as accurate.** The [offline calculation](rim_budget.py) uses the same [Windows 11 ARM64 mouse and keyboard replay](../windows-arm/README.md) at 96 DPI and 2× SwiftUI frames from macOS 27.2.1 (26B131). The dark gray inner rim needs to recover at least 3,207 absolute RGB error units across 5,148 channels to beat the circular control. Even with perfect knowledge of the reference, the 140 shared pixels can recover at most 2,292 across both bands combined.

Each 1× pixel supplies one RGB value to four SwiftUI samples. Either middle value of the four samples minimizes their summed absolute error in each channel. Every half-covered pixel is already at that minimum, so any improvement on one side there costs at least as much on the other.

| Samples inside out of four | Windows pixels | Current combined error | Minimum combined error | Available reduction |
| --- | ---: | ---: | ---: | ---: |
| One | 44 | 7,370 | 5,466 | 1,904 |
| Two | 56 | 12,952 | 12,952 | 0 |
| Three | 40 | 6,014 | 5,626 | 388 |

Holding the exterior error at or below its current sum leaves at least 23,676 inner error units (4.599 per channel) if only shared pixels change. Neighbors must recover at least 915 more units. Even across the entire rim, changing each channel by at most two RGB8 levels leaves at least 22,884 units, above the circular 22,762. This second bound gives each channel its own optimal shift and ignores any damage outside.

**Three levels suffice mathematically on this board.** The search used all the reference frames to choose one integer offset from −3 to +3 for each left-right pixel pair. Each offset applies equally to R, G and B on all three compact lenses, at rest and through the five backdrop positions. Pixels touching the interior stayed fixed. Changes fit within the existing one-point padding. All 36 inner and outer errors decreased, and no channel clipped. The same offsets cancel exactly across all 15 signed changes, including each return.

| Dark gray at rest | Changed pixels | Inner error change | Outer error change |
| --- | ---: | ---: | ---: |
| Shared pixels | 140 | −1,474 | +918 |
| Other rim pixels | 214 | −1,740 | 0 |
| Other exterior pixels | 218 | 0 | −1,758 |

The [calculated inner sum](rim_budget.json) falls to 22,754 (4.420). This result describes a feasible distribution of error on archived samples. The search uses the native mask and colors and produces no renderer assets. **The measured Windows error remains 5.044.** A shared shader experiment should adjust the reflected crest inside the contour and the shadow outside together. It should check subpixel movement, clipping, unfamiliar artwork and the [gray ramps](incident-light/README.md) before any production change.

## Repeat

Run the offline check from the repository root with NumPy and Pillow.

```sh
study=evidence/verification/shapes/coarse-rim
python3 "$study/verify.py"
python3 "$study/sampling.py"
python3 "$study/rim_budget.py"
```

For a fresh experiment use Chromium, the repository’s Playwright and Naga versions, and the extracted [preview](../../../performance/control-usage/README.md#web) from `bd30a2c43` with module `glassloom-0739c9e97c467abf`. Set `GLASSLOOM_WEB_PACKAGE` to its glassloom-web folder. The [preparation script](prepare.py) reads the original WGSL, verifies its digest and writes experimental shaders only to the chosen output directory.

```sh
out=target/compact-rim-test
python3 "$study/prepare.py" "$out"
node "$study/capture.mjs" "$out"
python3 "$study/verify.py" "$out"
```
