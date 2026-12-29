# Disclosure motion and deep outline navigation

The [SwiftUI disclosure study](../../../reference/interaction/DisclosureStudy.swift) used two ordinary state changes followed by four changes with SwiftUI's default animation. The first pair moved the content below the group immediately. The animated pair eased into place. Reversing partway through another expansion let the panel open slightly farther before closing.

The [Web controller](../../../ports/web/collections.mjs) keeps the panel's children mounted and moves focus back to the disclosure button before closing. It uses the shared spring with a 500 ms duration and carries displacement and velocity into a reversal. `animated: false` and reduced motion apply the change immediately. Pressing Tab into newly revealed content finishes the transition so the focused field is visible.

[Before](before.json) · [After](after.json) · [Light SwiftUI trace](swiftui/light.json) · [Dark SwiftUI trace](swiftui/dark.json) · [Accessibility client](swiftui/access.json)

## Measurements

An Apple M2 Max running macOS 27.3.1 (26C91) and Xcode 27.3 recorded active, key 2× windows in light and dark mode on December 29, 2026. Reduce Motion, Increase Contrast and Reduce Transparency were off. AppKit mouse events targeted the disclosure indicator. A separate AX client read the Folders disclosure triangle and pressed it twice. Its value moved from false to true and back. Folder contents appeared only in the middle observation.

ScreenCaptureKit sampled the top of the red marker below the group in a 304 × 224 pt window. Its top moved from 60 to 156 pt. The final two clicks were 108.3 ms apart in light mode and 100 ms apart in dark mode. The [browser test](../../../site/scripts/test-disclosure.mjs) advanced a controlled clock with the recorded event and presentation times. It read the actual marker position after each frame. The earlier example used a plain HTML details element, so the baseline measures the same content in a details element with an instant toggle.

| Per browser | Earlier mean error | Revised mean error | Largest revised error |
| --- | ---: | ---: | ---: |
| Light, 231 animated samples | 22.987 pt | 0.989–0.990 pt | 5.634 pt or less |
| Dark, 237 animated samples | 22.525 pt | 1.161–1.163 pt | 6.550 pt or less |

Chromium 161, Firefox 162 and WebKit 27.2 each queued at most one callback at a time and none at rest. Reduced motion queued no animation. At this height, the marker continued about 6.7 pt beyond its interpolated position at reversal in the [native light run](swiftui/light.json). The spring comparison includes that interval. Virtual timing isolates layout from browser presentation delays.

Separate real-time browser runs compared both colored regions at rest, open and closed again. The counts and first and last painted pixels matched in all 18 screenshots. Mouse release outside the trigger left the group closed. Space and Return toggled it. Tab revealed a text field, a nested group stayed open across a parent collapse, and the field kept its draft. Focus returned to the button before descendants became inert. Changing the motion preference during closing settled the panel. Disabled activation and teardown preserved the expected state.

## OutlineGroup

The [native sidebar](../../../reference/interaction/SidebarReference.swift) contained a leaf below six parents and a sibling at the root. A click followed by 18 arrow keys moved through the [same sequence](../../../reference/interaction/sidebar-deep.steps) in both [light](swiftui/light/leaf.png) and [dark](swiftui/dark/leaf.png) 248 × 192 pt sidebars. The browser tree sat inside a second scrolling container.

- All 114 browser checkpoints matched the selected ID, keyboard focus and selected row center. The outer scroll position stayed fixed and the tree kept one tab stop.
- The [stylesheet](../../../ports/web/layout.css) brings the icon 2 px toward the leading edge. Its center matched SwiftUI at every depth. At 200% text in a 162 px tree a long German label and five-digit badge formerly overflowed by 16 px. Constraining the indent and allowing the badge to wrap removed the overflow.
- In a mirrored Arabic layout each engine repeated four emulated taps per appearance. The smallest control dimension was 44 CSS px. Collapsing an ancestor hid the selected child, kept its ID and returned focus to the ancestor. The mirrored expand key restored focus to the child.
- The prior [collection replay](../collections/README.md) returned the same report. All 288 [handoff cases](../../../site/scripts/test-tree-handoff.mjs) also passed.

The native outline check covers settled positions. It excludes the text pixels, chevron timing and dynamic system colors. The Web study compares button semantics and content visibility. Physical touch, VoiceOver and Narrator speech, Linux expansion announcements and actual mobile frame presentation remain open.

## Reproduce

Install the site dependencies and Playwright browsers. The first command uses the saved native evidence. For a fresh reference, run the other two commands in a 2× Mac session where the AX client has access and the SwiftUI window can stay active.

```sh
node site/scripts/test-disclosure.mjs
scripts/capture-disclosure target/native-disclosure
node site/scripts/test-disclosure.mjs ports/web target/native-disclosure
```

The first argument can also name an extracted module directory containing `collections.mjs` and `layout.css`. To reproduce the earlier comparison, pass the module directory from revision `07f337315` followed by `--baseline`.
