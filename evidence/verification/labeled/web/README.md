# LabeledContent on Web

A long hint used to pull the editor away from the first line of its label. Compare the [previous WebKit row](before-webkit-de-light-1.png), the [revised row](after-webkit-de-light-1.png) and [SwiftUI](swiftui/de-light-1.png) at 264 pt. The field now aligns with the title even when the German hint wraps. The focus ring belongs to the active browser editor.

[Form columns](../../../../ports/web/layout.css) use the first text baseline. A caption scales with the body text. The [test](../../../../site/scripts/test-labeled-content.mjs) uses the title as the editor’s accessible name and the caption as its description.

```html
<div class="gl-form">
  <label class="gl-field">
    <span>
      <span id="name">Place name</span>
      <small class="gl-field-subtitle" id="hint">Shown on the map</small>
    </span>
    <input dir="auto" aria-labelledby="name" aria-describedby="hint" value="Lake">
  </label>
</div>
```

Use unique IDs for each pair. In a mirrored form, inheriting the page direction placed English names [against the right edge](inherited-firefox-ar-dark-2.png). Setting `dir="auto"` on the input lets the value determine its own direction. Compare the [revised Firefox editor](firefox-ar-dark-2.png) and [SwiftUI editor](swiftui/ar-dark-2.png).

## Measured differences

On December 29, 2026, a [hidden SwiftUI window](../../../../reference/interaction/LabeledReference.swift) on macOS 27.3.1 (26C91), Xcode 27.3, captured 18 states at 2×. We used Form columns with a 13 pt body, native caption and larger time value. English, German and Arabic ran in light and dark. The form used its intrinsic label width at 472 pt and reserved 45% of the inner width at 264 pt. A resize returned it to 472 pt. A second run reproduced the native accessibility report and all 18 PNGs byte for byte. Chromium 161, WebKit 27.2 and Firefox 162 repeated these changes at the same sizes and scale.

Each comparison measures the vertical distance between the lower ink edges of a label and its value, then subtracts that distance in the native image. This measures relative text placement, including descenders. The check allows 1 pt error. It does not read the typeface's internal baseline. The [previous CSS](before.jsonl) ran with equivalent caption sizing supplied by the fixture. The [new CSS](after.jsonl) provides its own caption style.

| Pair | Maximum earlier error | Maximum current error | Current comparisons within 1 pt |
| --- | ---: | ---: | ---: |
| Name above a caption and editable value | 24 pt | 0.5 pt | 54 / 54 |
| Destination and editable value | 4.5 pt | 0.5 pt | 54 / 54 |
| Arrival and large time | 2.5 pt | 0.5 pt | 54 / 54 |

Every earlier comparison exceeded 1 pt. In the new runs the second editor started 2 pt lower than SwiftUI. Width differed by up to 0.11 pt in compact layouts. The intrinsic Arabic caption in Firefox was narrower, leaving the field 6.78 pt wider. All other width differences were at most 0.7 pt. The test checks the 8 pt gap independently of glyph widths. The [existing marker tests](../../../../site/scripts/test-folders.mjs) passed in all six browser and appearance combinations with the new CSS, including hit testing and restoration.

## Input and reflow

The [native accessibility observations](swiftui/states.json) include two edits made through AXValue. The first changed Lake to Walk before narrowing and the second changed Bay to Hill before restoring. Each browser checked both editors by role, name and value at every step. Chromium’s accessibility tree also matched the two names, values and descriptions. Clicking the caption focused the first editor. Tab and Shift-Tab moved between editors and tapping the destination label focused its editor. Both edits and browser focus survived the resizes.

The reference requests no animation. The browser layout was unchanged after two additional animation frames at each width and restored the original boxes. At 200% text with reduced motion, all 18 additional narrow browser runs preserved focus without horizontal overflow or overlap between the caption and second editor. The hidden native window cannot measure active keyboard navigation. Desktop focus observations are in the [Form study](../../forms/README.md). Physical touch, spoken VoiceOver and Narrator output, mixed-script composition, precise glyph shapes and display timing remain open. The comparison covers label layout and editing. The browser supplies the text field face.

## Repeat on macOS

From the checkout root with Xcode and the [browser dependencies](../../../../docs/agent-inspection.md#first-replay), use an unused folder.

```sh
mkdir -p target/labeled-check
swiftc -parse-as-library reference/interaction/LabeledReference.swift -o target/labeled-check/native
target/labeled-check/native target/labeled-check/swiftui
diff -u evidence/verification/labeled/web/swiftui/states.json target/labeled-check/swiftui/states.json
node site/scripts/test-labeled-content.mjs > target/labeled-check/current.jsonl
```

The browser test reads the archived native images and accessibility data. Supply the versioned directory containing `layout.css` as the first argument to replay an unpacked Web preview. To save the browser PNGs, set `GLASSLOOM_LABELED_CAPTURES` to a fresh empty directory. To reproduce the earlier layout, extract `ports/web/layout.css` from commit `3258bd479` and pass its containing directory followed by `--baseline`. That mode reports alignment errors while retaining the input and accessibility checks.
