# Web Grid and GridRow

On December 29, 2026, Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 passed representative comparisons for [Glassloom’s mounted grid](../../../../ports/web/layout.css) on macOS 27.3.1 (26C91). The [replay](../../../../site/scripts/test-grid-parity.mjs) compares the same CSS across engines with the [SwiftUI reference](../../../../reference/interaction/GridReference.swift). The grid arranges content without drawing glass or taking focus. Its children own their input, appearance and accessibility.

## Track sizing and movement

The layout uses three content-sized columns, a 12 pt column gap and the default 8 pt row gap. SwiftUI ImageRenderer captured 440 × 312 pt scenes at 2× in both appearances and layout directions. It ran offscreen with Xcode 27.3 (27C47). The [browser results](results.json) cover ordinary and reduced motion. Neither scene requests an implicit animation. The replay samples geometry on the edit and on two successive animation callbacks.

| Check | Observation |
| --- | --- |
| Intrinsic size and alignment | Widths changed from 80, 100 and 88 pt to 116, 132 and 88 pt when a row with only two cells appeared. The second column kept its trailing edge in both directions. Removing that row restored all boxes. |
| Unsized axes | A full-width rule stretched from 292 to 360 pt. A two-column cell expanded from 192 to 260 pt. Neither widened its tracks. A vertically flexible cell took its neighbor’s 60 pt height. |
| First baseline | Three colored cells expose guides 36, 28 and 40 pt from their tops. A second layout raises the last guide from 40 to 10 pt and allows the first row to project above its natural height. Both layouts were tested centered, plus the second aligned to the bottom. |
| Pointer | Playwright clicked every painted tile center and the empty third position of the incomplete row. All 2,160 hit tests reached the intended tile or gap. |

All 216 browser captures matched the corresponding SwiftUI pixels within one level per sRGB channel. The 648 geometry samples include insertion, removal and restoration. These measurements cover explicit cell sizes, column spans and alignment guides. They do not measure font shaping or presentation latency.

## Why the row height matters

With [automatic row heights](intrinsic.json), the ordinary and bottom-aligned layouts matched in all 144 frames. In the remaining 72, centering the grid with the raised guide placed it 13 pt too low. In the [initial light frame](swiftui/light-ltr-initial-centered-overhang.png) 73,264 pixels differed. Shifting the whole image up 13 pt accounted for every difference. The three cells were still aligned with one another.

For a row with explicit cell heights, propose the tallest natural height before aligning the guides. The baseline then extends above that space as it does in SwiftUI. This example uses the same three heights as the cells and does not need an offset tied to the measured difference.

```css
.gl-grid-row.guide {
  align-items: first baseline;
  block-size: max(56px, 44px, 64px);
  align-content: end;
}
```

The comparison uses this rule for all three arrangements. Automatic inference of the natural height for arbitrary text, wrapped content and custom baselines remains open.

## Focus and accessibility

The [native key window](swiftui/fields.json) used light appearance at 2×, standard contrast, normal transparency and motion, and macOS Keyboard Navigation off. A separate [AX client](../../../../reference/interaction/StackPanelAX.swift) focused the first editor and sent **a**, Tab, **b**, Shift-Tab to this process. Entering **a** inserted a wider single-cell row. The focused name field moved 20 pt right and 24 pt up. Typing **b** in the city field removed that row and restored both field positions.

The browser replay compared both fields at six stops in each of 12 runs. All 72 checks matched the native bounds, focus, names, enabled state and values. The accessibility snapshots included the extra address label only while its row was present. Each run ended with emulated touch taps on both fields. This verifies accessibility structure and routed input. Screen reader speech, physical touch, active keyboard overlays, fractional display scales and implicit row animation remain untested.

## Reproduce

With the [browser dependencies](../../../../docs/agent-inspection.md#first-replay) installed, run from the repository root. The first command checks the explicit proposal. The second records the known intrinsic difference and fails on any displacement above 13 pt or any unexplained pixels.

```sh
node site/scripts/test-grid-parity.mjs > target/grid-results.json
node site/scripts/test-grid-parity.mjs --intrinsic > target/grid-intrinsic.json
```

For a packaged replay pass the extracted versioned module directory containing `layout.css` as the first argument. For fresh native captures use a logged-in Mac with Accessibility permission, leave the short-lived study window active and supply an unused directory.

```sh
scripts/capture-grid-reference target/grid-swiftui
node site/scripts/test-grid-parity.mjs ports/web target/grid-swiftui > target/grid-repeat.json
```
