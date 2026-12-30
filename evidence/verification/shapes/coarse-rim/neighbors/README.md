# How sharply must the compact rim correction change?

**A fixed neutral adjustment must change by at least four RGB8 levels between two adjacent pixels.** Capping each adjustment at ±3 raises the minimum jump to five levels. Both minima are attainable on the archived board. Neither result verifies a shader. The [Windows dark rim](../../windows-arm/README.md) still measures 5.044 against the circular control’s 4.422.

The [previous calculation](../README.md#can-changing-only-the-140-shared-pixels-work) found enough recoverable error around the silhouette to reach the target. This test asks whether the correction itself can be spatially smooth. It uses the original Windows 11 ARM64 build 26300 mouse and keyboard replay in UTM at 96 DPI and the SwiftUI mask and artwork on macOS 27.2.1 (26B131) at 2×. No new input or display timing was recorded.

## Constraints

Allow an independent integer offset at each of the 816 Windows pixels touching the inner or outer 2 pt band, inside the renderer’s one-point padding and clear of the protected interior. All other offsets are zero. Include horizontal and vertical neighbors across that boundary. Unlike the earlier calculation, the two sides need not be symmetric.

Add the same offset to all three channels on all three compact lenses, with no clipping. Hold it fixed over all backdrop positions. This exactly preserves all 15 signed image changes. Keep the error from increasing on either band at any of the six distinct poses for each lens. Measure errors against every original SwiftUI sample. To win, the static gray inner sum must fall from 25,968 to less than 22,762 over 5,148 channels.

| Maximum offset | Maximum adjacent jump | Static gray inner error | Result |
| --- | ---: | ---: | --- |
| Unrestricted | 3 | At least 4.439 | Cannot pass |
| ±4 | 4 | 4.369 in one solution | Feasible |
| ±3 | 4 | At least 4.426 | Cannot pass |
| ±3 | 5 | 4.414 in one solution | Feasible |

Both constructed examples improved all 36 band scores. They use the reference pixels to test feasibility. They are unsuitable for drawing glass. A jump in the correction is a spatial difference, not a measurement of flicker. Before using a contour adjustment, move the **lens** in fractional steps over a fixed background and compare adjacent frames with SwiftUI. The earlier [moving artwork test](../incident-light/README.md) held the lens still. Corrections that vary with the sampled light, shift different channels separately or change the signed response fall outside these bounds.

## Check the limits

From the repository root with NumPy and Pillow, run the [offline verifier](verify.py).

```sh
python3 evidence/verification/shapes/coarse-rim/neighbors/verify.py
```

Each editable point is within three orthogonal steps of a frozen point. With a maximum jump of three, offsets outside ±9 are therefore impossible. For each pixel enumerate all allowed offsets and their contributions to each band’s error change. A negative change is an improvement.

The [certificate](weights.json) lists pairs of edge index and signed weight, keyed by jump. The verifier sorts unique undirected edges by their endpoints. For each edge with weight `w`, add `w × (offset₁ − offset₂) − |w| × jump`. This expression cannot be positive for a valid correction. Also add the exterior error changes for gray at +40 pt and plum at rest, weighted by one and three. These two terms alone suffice from the 35 other band constraints.

Adding these terms to the gray inner change multiplied by six for jump three, or eight for jump four, can only lower the sum. Now each pixel can minimize its own contribution independently. Dividing back and rounding the maximum recoverable integer error down yields **3,116** and **3,183**, both below the required **3,207**. This calculation uses integer arithmetic and requires no solver.

Add `--solve` to construct the feasible examples with SciPy (tested with 1.18.1). The search first allows each pixel to mix offsets, then rounds to a single offset and checks every constraint against the original images with integers. The measured inner sums were 22,493 and 22,721. Other feasible choices can score differently. The verifier does not write offsets or alter the release test.
