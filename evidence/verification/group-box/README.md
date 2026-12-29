# Grouped editors and text commands

Placing related editors inside a native HTML fieldset used to add an extra border, padding and a minimum width. A long legend pushed the editor outside its pane. A separate problem affected standalone commands. Save, Edit and Send each occupied a 36 px square intended for an icon.

The [Web stylesheet](../../../ports/web/layout.css) now supports a `fieldset.gl-box` with a `legend.gl-box-title` and a `.gl-box-body`. A fieldset without a visible legend can have an accessible name. On a standalone `.gl-control-group`, `data-gl-inline` lets each text button fit its label and wrap onto a new line. The toolbar retains its icon layout.

## Paired checks

The [SwiftUI study](../../../reference/interaction/GroupBoxStudy.swift) ran in a 420 × 288 pt active key window at 2× on December 29, 2026. Host macOS 27.3.1 (26C91), Apple M2 Max and Xcode 27.3. The [light](swiftui/light.json) and [dark](swiftui/dark.json) captures used standard motion, contrast and transparency. Browser runs used Chromium 161, WebKit 27.2 and Firefox 162 on the same Mac at 2×. The dark browser pass also requested reduced motion. Both native groups change layout without a timed transition.

| Observation | [Earlier CSS](before.json) | [Revised CSS](after.json) |
| --- | ---: | ---: |
| Largest input position or size error against SwiftUI | 27.5 pt | 0 pt |
| Largest overflow at 200% text in 160 or 214 px | 280 px | 0 px |
| Worst mean channel error in the box area, out of 255 | 15.991 | 0.246 |
| Largest command position or size error | 46.05 pt | 0.617 pt |
| Largest difference at the sampled press positions, out of 255 | 49 | 1 |
| Smallest button dimension under coarse pointer emulation | 36 px | 44 px |

The [browser test](../../../site/scripts/test-group-box.mjs) repeats four positions in each appearance. A nested box and a box without a visible title move from [372 pt](swiftui/light-wide.png) to [214 pt](swiftui/light-compact.png), [mirror](swiftui/light-rtl.png) and return. All 24 frames match the four marker positions. The image metric compares the full 840 × 380 pixel region ending at the last box, including background, markers, insets and corners. At most 80 pixels in any frame differed by more than two levels on a channel. It excludes the text buttons below. Button geometry comes from the [native accessibility tree](swiftui/tree.json). The direct input study used AppKit mouse events and matched browser mouse positions. Each press sample checks one neutral background channel four points below the top of a command, including the disabled middle button. The native [held Save](swiftui/light-hold-50.png), [held Edit](swiftui/light-hold-101.png) and [held Send](swiftui/light-hold-153.png) recordings use a 280 ms hold. The [released](swiftui/light-released.png) image and the browser releases returned to their own resting pixels exactly. These checks do not grade text rasterization or intermediate frame timing.

A separate [accessibility client](../../../reference/interaction/GroupBoxStudyAX.swift) activated Save and Send via AXPress. The [field client](../../../reference/interaction/StackPanelAX.swift) focused Name, typed A, moved to City with Tab, typed B and returned with Shift-Tab. The [recording](swiftui/fields.json) contains the field names, values, frames and application focus. All 36 browser checkpoints matched. The keyboard command pass skipped disabled Edit and triggered [both actions](swiftui/actions.json) with Space. Chromium’s accessibility tree contained three named groups, two editors and the enabled states of all buttons. SwiftUI exposes the first group title as a child heading. The Web fieldset uses its legend as the group name.

The additional browser touch check exercised 36 taps across both reading directions at 100% and 200% text. The same actions fired in each pass. Hardware touch, assistive speech, custom palettes, alternate group materials and continuous presentation timing remain open.

## Reproduce

Run from the checkout root with the site dependencies and Playwright browsers installed. The first command uses the saved SwiftUI results. The second compares an extracted preview. To record new native results, grant Accessibility to the client and leave the three short test windows active. The capture script requires a new destination.

```sh
node site/scripts/test-group-box.mjs
node site/scripts/test-group-box.mjs target/unpacked/glassloom-web/glassloom-*
scripts/capture-group-box target/group-box-native
node site/scripts/test-group-box.mjs ports/web target/group-box-native
```

To reproduce the earlier layout, save `ports/web/layout.css` from commit `0c7fda42b` in a separate directory and pass that directory followed by `--baseline`. Both browser runs used the same semantic markup.
