# Web stack verification

On December 28, 2026, Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 passed the representative comparisons for HStack, VStack, ZStack, Spacer and Divider. The [replay](../../../site/scripts/test-layout-parity.mjs) ran on macOS 27.3.1 build 26C91, headless, at 2× with WebGL 2. It used Playwright mouse and keyboard input, DOM activation and accessibility snapshots. [Measurements by engine and appearance](results.json) include each keyboard stop.

## Appearance and layout changes

The [SwiftUI scene](../../../reference/interaction/StackReference.swift) and [Web scene](../../../site/src/components/StackScene.astro) use the same 520 × 352 layout. The [current native measurements](../layout/metal/results.json) match the earlier [reference masks](../../interaction/stacks/results.json) for the states and hits in both appearances. SwiftUI used a key window, standard contrast and normal transparency and motion.

| Test | Result in light and dark |
| --- | --- |
| Horizontal and vertical stacks | All 14 visible tile boxes matched in logical units. The largest raster edge difference was 0.5 pt. Top and bottom alignment, leading and trailing edges and reversed order all matched. |
| Spacer | Each flexible space measured 92 pt in the wide row. They reached the 24 and 12 pt minima in mirrored order and restored to 92 pt. |
| Divider | The horizontal, vertical and glass separators were one point thick. Centers differed by at most 0.5 pt and local contrast by at most 1.34 levels out of 255. |
| Overlap and clipping | Pointer activation reached Mint, Blue and Coral in order. Neither clipped overflow strip accepted the press. A final center press reached Mint again. Visible areas matched SwiftUI. |
| Reflow | No implicit animation is requested in the reference. Across 72 browser samples during compact and restored layout with ordinary and reduced motion, all boxes matched the corresponding native state and Mint kept focus. The restored region was pixel-identical to the wide frame. |

## Focus and accessibility

The [two-row SwiftUI panel](../../../reference/interaction/StackPanel.swift) combines all five primitives. Its [two AXPress actions](../layout/native-switches.json) and [field traversal](../layout/native-fields.json) were recorded at 2× in light appearance. The Web fixture uses the same layout with Glassloom switches and HTML text fields. Both appearances matched the native centers, enabled states, names and values at the three switch checkpoints and six text checkpoints. Native AXCheckBox corresponds to a Web switch. Its larger 63 × 44 Web target stays centered on the native 54 × 24 allocation.

macOS Keyboard Navigation was off. We compared Tab and Shift-Tab between text fields, including typing `a` and `b`. Switch activation used DOM clicks without moving focus. On the clipped tiles we also tested keyboard traversal and Space. WebKit needed Option-Tab to include buttons.

The previous system-colored outline on Mint measured only 2.10∶1 in dark Chromium. An inset black outline now measures 10.01∶1 on Mint, 6.06∶1 on Coral and 4.98∶1 on Blue. Forced colors retain the system highlight.

| Previous Mint focus | Current Mint focus |
| --- | --- |
| ![White outline inside the green tile](previous.png) | ![Black outline inside the green tile](current.png) |

## Repeat the comparison

Run `python3 scripts/verify-layout-parity.py` to compare the archived Web scores, reflow samples and panel events against the SwiftUI observations. To remeasure pixels, use the live replay.

Build the site with `npm --prefix site run build` and serve `site/dist` on loopback. With the project Playwright browsers and Python measurement dependencies installed, run the following command from the repository root. Add `--write` to replace the measured report after review.

```sh
SITE_URL=http://127.0.0.1:4321 node site/scripts/test-layout-parity.mjs
```

These checks cover standard spacing and the explicit proposals above. Custom alignment guides, competing layout priorities, high-contrast separators over other materials, fractional display scaling, speech, hardware touch, implicit SwiftUI animations and display timing remain outside this comparison.
