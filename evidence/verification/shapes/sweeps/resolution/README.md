# How much motion survives at 1×

**Keep the Windows comparison open.** All 66 half-point changes that missed the [original motion check](../README.md) also miss when we substitute the closest possible 1× RGB change in squared error. For those 66 changes, **80.73% of squared error** comes from detail a single Windows pixel cannot represent on the original SwiftUI grid. Of the remaining error, **97.12% falls on or near the moving contour**. This points to the rim and adjoining shadow as the next place to test a shader change.

## Why a sharper response can score better

The original check asks whether the observed change lies closer to the SwiftUI change than to no change at all. It passes when the signed RGB gain exceeds 0.5. We kept that test intact and applied it a second time to an idealized 1× image. Both columns below use all four native samples per Windows pixel in the comparison.

| Direction | Windows 11 ARM | Least squared error at 1× |
| --- | ---: | ---: |
| Horizontal | 32/96 | 0/96 |
| Vertical | 96/96 | 26/96 |
| Diagonal | 94/96 | 42/96 |
| Total | 222/288 | 68/288 |

For dark gray horizontal travel, Windows gain was 0.3834. The closest 1× response scored 0.3793. For vertical travel on dark teal and cream, Windows gain was 0.6970 versus 0.5023 for the closest response. All 16 Windows changes in that vertical sequence passed even though the excess error accounted for 45.42% of the total.

For example, let one channel change by four levels at just one of four SwiftUI samples. One level across the pixel minimizes squared error and gives a gain of 0.25. Three levels pass with a gain of 0.75 while increasing squared error from 12 to 28. Amplifying movement solely to clear the threshold can make the match worse.

## Where the remaining error lies

Each row covers both appearances, all three backgrounds and all three directions. The last five columns divide the squared error **above the 1× minimum** among disjoint regions of the moving mask.

| Half-point changes | Minimum as share of total error | Body | Inner 2 pt | Crossed contour | Outer 2 pt | Farther outside |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All 288 | 79.35% | 1.58% | 51.80% | 23.05% | 23.44% | 0.13% |
| 66 Windows misses | 80.73% | 2.74% | 44.37% | 21.69% | 31.07% | 0.14% |

We moved the independent [SwiftUI mask](../../../../../reference/interaction/ShapeReference.swift) to both endpoints of each change. A sample that switched sides belongs to the crossed contour. Other samples count toward a rim band if they fell within 2 pt of either edge on that side. We used the [same erosion](../../../../../scripts/verify-shapes.py) as the still-image study. In a separate measurement, the strip within 2 pt of the fixed vertical color split accounted for only 1.78% of excess error on the 66 misses. Optical sampling can carry a background boundary far from the strip. Rotating that boundary remains necessary to separate direction from backdrop effects.

## How to check the arithmetic

Let `y` be the signed change on the 2× SwiftUI grid, `x` the Windows change repeated over each group of four samples, and `z` the unrounded per-channel mean of `y` in each group, also repeated. Each group of `y − z` sums to zero. Multiplying by any constant change within that group still sums to zero. Thus the total squared error splits exactly into two terms.

```text
sum((x − y)²) = sum((y − z)²) + sum((x − z)²)
                1× minimum      excess error
```

The [grader](verify.py) multiplies all channels by four before squaring to keep integer arithmetic. The [recorded sums](results.json) use those units. Divide `seen` or `represented` by `energy` for Windows or ideal gain. The minimum permits fractional values and independently optimal changes at every step. An actual sequence of 8-bit frames can have further constraints. This is a lower bound on total error. The two terms need not add to the observed error within an individual band.

## Conditions and replay

The [archived sweeps](../capture.json) used Windows 11 ARM64 build 26300 at 96 DPI in UTM with Red Hat VirtIO and Neptune on December 30, 2026. The Windows driver sent C key events to a foreground window. SwiftUI on macOS 27.3.1 (26C91) supplied scripted 2× poses in Aqua and Dark Aqua at standard motion, contrast and transparency. The separate white mask was recorded on macOS 27.2.1 (26B131) with the same geometry. The comparison uses settled samples at every second quarter-point command. It does not establish physical presentation, 1× SwiftUI output, touch behavior or a fix for the [static dark rim](../../coarse-rim/README.md).

Run from the repository root with NumPy and Pillow.

```sh
python3 scripts/verify-default-sweeps.py
d=evidence/verification/shapes/sweeps/resolution
python3 "$d/test_resolution.py"
python3 "$d/verify.py"
```
