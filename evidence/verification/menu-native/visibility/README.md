# Seeing a translucent submenu against dark glass

At the Child stop, SwiftUI and Glassloom both show the Layers and Style panels. The original comparison counts zero in the dark appearance. The teal field remains visible through the glass, so an interior can change by much less than the 45 RGB codes required by the [original detector](../../../../scripts/verify-menu-native-tree.py). It also looks for a fixed gray in a parent row that now transmits teal.

These [56 captures](results.json) pair 14 keyboard stops in each appearance on macOS 27.3.1 (26C91) at 2×. The [replay](../../../../reference/interaction/MenuReplay.swift) opened Layers with the pointer and used Quartz keys with Keyboard Navigation on. Reduce Motion, Reduce Transparency and Increase Contrast were off.

## What the pixels show

The [additional check](verify.py) tests three fixed panel locations in every frame. Each app shows the expected 22 panels and leaves the other 20 locations empty per appearance. All 36 highlighted ancestor rows start at their expected left edge and span 24 pt vertically at the measured strips.

| Appearance and renderer | Smallest rim step in RGB codes | Lowest share of sharp text edges |
| --- | ---: | ---: |
| Light SwiftUI | 120.67 | 7.25% |
| Light Glassloom | 154.67 | 7.73% |
| Dark SwiftUI | 45.00 | 5.23% |
| Dark Glassloom | 78.33 | 5.78% |

The largest difference between the two apps in the change of parent tint was one RGB code in light mode and two in dark mode. The [strict report](results.json) records 8 of 14 matching stops in light mode and 3 of 14 in dark mode. It preserves the original panel counts, fixed-gray masks, selection geometry and mean RGB errors. The only remaining flags concern panel visibility and ancestor highlights. The larger rim steps on Glassloom also show that an edge can be visible and still have different contrast from SwiftUI.

## Where a selected command meets a submenu

The active blue rectangles now agree at all 18 selected stops. Both apps also show no active selection at the other ten stops. Previously, Style and Weight each differed by 0.5 pt during preview. The original comparison still checks exact bounds.

We measured where the highlighted parent touches the left edge of the new panel. Each 4 × 6 pt sample straddles the edge, centered at (245, 170) for Style and (346, 229) for Weight. The table gives mean absolute differences from SwiftUI over all RGB channels in the 8 × 12 physical pixels. The outside half includes the shadow over the parent and the inside half includes the child’s rim.

| Appearance and parent | Outside, before → after | Inside, before → after | Combined, before → after |
| --- | ---: | ---: | ---: |
| Light Style | 23.48 → 11.06 | 18.58 → 18.40 | 21.03 → 14.73 |
| Light Weight | 23.78 → 11.06 | 18.35 → 16.88 | 21.07 → 13.97 |
| Dark Style | 27.26 → 13.38 | 11.22 → 5.79 | 19.24 → 9.59 |
| Dark Weight | 27.20 → 13.34 | 11.48 → 5.83 | 19.34 → 9.58 |

The first inside pixel picked up blue in both apps and the blue channel decreased when the keyboard entered the child. Comparing the active and inactive states requires a median increase of more than two codes in blue, a decrease of more than eight codes in red and a decrease in green. Its median blue value in dark mode was 201 in Glassloom and 200.5 or 205.5 in SwiftUI. In light mode it reached only 209 against SwiftUI’s 255. Most of the light-mode gain came from the outer half.

The [earlier comparison](../retina/after.json) was reproduced on `2de405779`. The two `*-before.rgb.xz` files preserve its contact samples in SwiftUI then Glassloom order, with Style followed by Weight for each app. SwiftUI’s repeat differed by one level in one dark channel sample. Every other reference value in these patches matched.

## How to interpret the checks

- **Panel edges.** On the exact top and bottom scanlines of each panel, compare the first interior pixel with the adjacent exterior pixel. The median increase in mean RGB must exceed 20 on both edges. The bottom edge must extend across the panel except for up to 24 pt combined at the rounded ends. Its center must lie within 0.5 pt of the intended center.
- **Visible content.** Inside a 25 pt strip through the labels, over 3% of horizontal pixel pairs must differ by more than 35 codes in mean RGB. This rejects an empty outline. An absent panel must have under 1% such edges and both rim steps below five codes.
- **Parent selection.** Compare Style with its own unselected pixels at First and Weight with its own at Child. Measure blank strips between the labels and arrows, then check the leading edges separately. The tint must move all channels in the expected direction by more than 8 and less than 30 codes. Allow at most four codes of change in adjacent strips and three codes of difference between the two apps’ median changes. The active blue selection stays in the original geometry test.
- **Negative tests.** The check rejects 128 deliberate failures across both renderers and appearances. These include missing and stale panels, misplaced rims, empty outlines, missing or extra tints, one-pixel shifts along both axes, a solid gray fill and missing or persistent blue at the contact edge.

This test is specific to the 640 × 340 pt fixture and its uniform teal field. It samples row height and leading position. It cannot establish full shape fidelity, motion timing, behavior on other backgrounds or matching translucency throughout the panel.

## Reproduce

Run from the repository root with Python, NumPy and Pillow. The archive stores every RGB pixel used by the unmodified comparison in keyboard order. The replay reconstructs all four image sets, recomputes the original comparison and requires an exact match to the saved report before it tests the additional signals.

```sh
python3 evidence/verification/menu-native/visibility/verify.py
python3 evidence/verification/menu-native/visibility/verify.py --unpack target/menu-visibility
```

For a new recording on a 2× Mac, run `scripts/compare-menu --tree --keyboard-navigation`. Keyboard Navigation is restored after capture. The original detector can report differences and exit nonzero after writing its results. Pass the printed capture path to `verify.py --capture PATH` to inspect both results. Add `--save NEW_DIRECTORY` to keep a separate lossless archive.
