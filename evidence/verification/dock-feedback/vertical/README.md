# Leaving and returning to a tab at the same horizontal position

Hold **Saved**, drag to **Mix**, wait for the glass to settle and move straight down out of the tab bar. The preview should return to Saved. Previously the DOM updated but the rendered title stayed on Mix until another interaction woke the surface.

The [shared dock](../../../../ports/web/editor-dock.mjs) now invalidates a settled tablet plate once when its preview changes at a fixed horizontal position. Existing motion and placement updates still supply their own frames. The phone continues to color only the portions of symbols and labels inside the lens.

| Observation | [Earlier package](before.json) | [Revised source](after.json) |
| --- | ---: | ---: |
| Standard motion, one wake per boundary crossing | 0/18 | 18/18 |
| Standard motion, correct accent on the plate | 6/18 | 18/18 |
| Reduced motion, one wake and correct accent | 18/18 | 18/18 |
| Repeated positions with no extra wake | 36/36 | 36/36 |
| Correct result after lift | 24/24 | 24/24 |

With standard motion the stale plate happened to match the destination again on all six re-entries. All 12 exits showed the wrong color. The revised test checks both the invalidation and the drawn color independently. In both builds, lifting outside kept Saved and sent no callbacks. Lifting after re-entry selected Mix exactly once. Focus, the visible panel and `aria-selected` stayed on Saved throughout the preview.

## Method

On December 28, 2026, Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 ran on macOS 27.3.1 (26C91), Apple M2 Max. The [browser replay](../../../../site/scripts/test-dock-feedback.mjs) dispatched synthetic touch pointer events at 820 × 844 CSS px and 2× scale, in light LTR and dark RTL. Each run tested releasing outside and returning before release. The earlier package was `glassloom-b77a07a4ea50d1fb`.

Once the lens settled, the replay requested the production canvas only when the dock invalidated it. It sampled the central 76% of each button and identified the test accent `#ee0000` by counting more than ten pixels with red above 160 and green and blue below 80. These checks cover the plate before GPU composition. Physical input, display timing, speech and native SwiftUI behavior on this particular path remain unverified.

With site dependencies and Playwright browsers installed, run from the repository root.

```sh
node site/scripts/test-dock-feedback.mjs
node site/scripts/test-dock-feedback.mjs target/unpacked/glassloom-web/glassloom-*
```

For an earlier package append `--baseline` to the second command to collect the failing counts.
