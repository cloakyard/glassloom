# Adaptive layout inside Web components

A resize can replace a toolbar while its Save button has keyboard focus. Scrolling can also move that toolbar without resizing it. The [Web controllers](../../../ports/web/adaptive.mjs) now skip hidden and inert matches when transferring focus and listen for scroll events in the shadow trees of both measured boxes.

## Comparison with SwiftUI

The [reference](../../../reference/interaction/AdaptiveLayoutReference.swift) ran in an inactive, offscreen macOS 27.3.1 (26C91) window at 2× using Xcode 27.3 (27C47) on December 29, 2026. It recorded [84 layouts and 42 transform samples](swiftui.json) from SwiftUI. Each of the 156 accessible buttons received an accessibility press. The [browser replay](../../../site/scripts/test-adaptive-layout.mjs) ran on the same Mac at 2× in Chromium 161, WebKit 27.2 and Firefox 162. It exercised English, German and Arabic in both directions of layout, with dark appearance paired with reduced motion. Light tests used a mouse and dark tests used Playwright touch. Both used keyboard input.

| Observation | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Correct frames when only a scroll offset changed | 0 / 36 | 36 / 36 |
| Entire scroll sequence delivered for two slotted boxes | 0 / 18 | 18 / 18 |
| Fallback focus with an unavailable key match | 0 / 36 | 36 / 36 |
| Direct button geometry reads when transferring to the last of 64 controls | 64 | 1 |
| Correct button sets, keyboard focus and activation | 252 / 252 | 252 / 252 |
| Matching translated and scaled bounds | 126 / 126 | 126 / 126 |

### ViewThatFits

The row tests a long title, compact title and single action. It measures intrinsic widths with explicit minimums and keeps the last action visible even at 70 pt. At a constant 276 pt proposal, doubling the font size from 15 to 30 pt selected shorter English and German labels. Arabic kept its full label. All engines matched the native choices, including the two exact boundaries. The largest difference between Web target centers and SwiftUI accessibility frame centers was 0.094 pt. The Web buttons were at least 44 × 44 CSS pixels. The [earlier pixel comparison](../../web/adaptive.json) covers fixed alternatives on horizontal, vertical and both axes at 1× and 2×.

Across 96 branch switches the Save command retained keyboard focus. All 252 Enter presses, 126 clicks and 126 taps reached that command once. The test refocuses the button after pointer activation before starting the next proposal. Playwright checked role and name in every engine. Chromium also exposed the expected labels in order and the focused button in all 84 browser accessibility trees.

When a matching key lies inside an inert or invisible subtree, the next available control receives focus. A separate case counted direct calls to `getClientRects()` on 64 candidate buttons. The controller now checks the matching key first. The count covers API calls only. Layout passes and elapsed time were outside this measurement.

### GeometryReader

SwiftUI moved two ancestors by controlled offsets. The Web test used actual nested scroll containers inside separate shadow roots. For each proposal, the delivered callback had to agree with the SwiftUI local, named and global coordinates. The independent slot test scrolled the target and its origin in separate shadow trees. Their relative vertical distances followed −40, −50, −30, −20 and −40 CSS pixels.

The transform sweep stepped from 1× to 1.5× and back with a concurrent translation. Each step called `reader.refresh()` twice. The six changed poses each produced one callback. The comparison uses the Web reader's viewport and relative bounds. SwiftUI local size stays unscaled, so that column uses the element's layout dimensions. The Web reader's `local` property intentionally reports the visual size at a zero origin. Destroying the reader stopped callbacks after another scroll and resize.

These samples cover layout transitions. Display timing, hardware safe areas, slotted content reassigned after mount, VoiceOver speech, physical touch and Dynamic Type remain open. The host must refresh after position-only transforms and remount after moving the observed node into a different shadow tree.

## Repeat on macOS

From the repository root, use the [browser dependencies](../../../docs/agent-inspection.md#first-replay), Xcode and an unused output directory. The browser test reads the archived SwiftUI comparison. Check any changed reference values before comparing a new system.

```sh
mkdir -p target/adaptive-layout/before
swiftc -parse-as-library reference/interaction/AdaptiveLayoutReference.swift -o target/adaptive-layout/native
target/adaptive-layout/native > target/adaptive-layout/swiftui.json
diff -u evidence/verification/adaptive-layout/swiftui.json target/adaptive-layout/swiftui.json
node site/scripts/test-adaptive-layout.mjs > target/adaptive-layout/after.jsonl
git show 3258bd479:ports/web/adaptive.mjs > target/adaptive-layout/before/adaptive.mjs
git show 3258bd479:ports/web/layout.css > target/adaptive-layout/before/layout.css
node site/scripts/test-adaptive-layout.mjs target/adaptive-layout/before --baseline > target/adaptive-layout/before.jsonl
```

For the Web preview, pass its extracted module directory containing `adaptive.mjs` and `layout.css` as the first argument. The font metrics use the Mac system fonts.
