# Recovering from an empty search

A search can finish while a person has keyboard focus on “Clear search”. If a new match replaces the empty view, the browser can lose focus when the button disappears. [Search](../../../ports/web/search.mjs) now returns focus to the field in that case. It leaves focus on the button after another miss and respects an app that moves focus elsewhere.

The [empty view](../../../ports/web/layout.css) centers content when it fits and starts at the top when it would overflow. A description wraps at 24 em, matching the 360 pt line width in the wide SwiftUI example at a 15 px body size.

## Comparison

The [SwiftUI reference](../../../reference/interaction/UnavailableReference.swift) used an offscreen, inactive macOS window at 2×. It recorded a custom title, description and action in English, German and Arabic, including right-to-left layout. Each language ran at 320 × 376 and 820 × 376 pt in light and dark. The [12 native accessibility trees](swiftui.json) supplied the label order, bounds and control roles. An accessibility press on each native button invoked its action once.

The [Web test](../../../site/scripts/test-unavailable.mjs) loaded the exported `mountSearch` and `mountGlassButton` in a headless browser, with a labeled region and the opaque action face. Every browser repeated the same 12 layouts at 2×. The [earlier build](before.jsonl) was `glassloom-d6739b7e5b8858a8`. The [revised build](after.jsonl) was `glassloom-7267b11fe46fc5be`.

| Observation | Before | After |
| --- | ---: | ---: |
| Focus returned to Search after data arrived | 0 / 36 | 36 / 36 |
| First line above the scrollable area at 200% text | 36 / 36 | 0 / 36 |
| Largest unreachable distance | 137.07 px | 0 px |
| German descriptions with the native two lines | 6 / 12 | 12 / 12 |
| Largest vertical center difference across titles, descriptions and actions | 14.5 px | 5.5 px |

Each revised horizontal center was within 0.24 CSS px of the native center. The two text heights matched within 1 px. The Web action keeps a minimum height of 44 px for touch. The SwiftUI desktop button measured 24 pt high. The screenshot check counts pixels per row with at least 4.5∶1 contrast against the canvas or the button face. Every revised row had at least 609 such pixels. This detects missing ink and does not grade every antialiased edge.

## Input and accessibility

- The keyboard moved from the editor to the action with Tab in Chromium and Firefox or Option-Tab in WebKit. Holding Space raised pressure without firing. Releasing it cleared once, removed the empty region and returned focus. The test waits two animation frames after each external update to catch deferred focus loss.
- Both left and right mouse exits cancelled. A disabled click made no change. At 200% text the test requested increased contrast and reduced motion. In a 142 px tall scrolling region the browser displayed a long mixed-script query with literal markup as isolated text. A tap on the action cleared once. No panel scrolled horizontally.
- Chromium additionally checked exposed roles and names in its accessibility tree. All browsers used role and name queries. Four English layouts repeated a browser-routed touch hold and cancellation with each motion preference. The face grew about 16 px in normal motion and 0 px with reduced motion. Every cancellation returned to rest without clearing. The empty view itself has no independent transition. See the [shared button comparisons](../press-parity/README.md) and [standard search states](../search-parity/README.md).
- Runs on December 29, 2026 used Apple M2 Max, macOS 27.3.1 (26C91), Xcode 27.3 (27C47), WebKit 27.2, Chromium 161.0.8219.4 and Firefox 162.0.1. System Increase Contrast, Reduce Motion and Reduce Transparency were off. Browser settings were emulated. This verifies the Web empty state with one recovery action. VoiceOver speech, physical touch, tablet trackpad handoff, presented frame timing, arbitrary action groups and the desktop Glassloom implementations remain outside this comparison.

## Reproduce

From the checkout root on macOS with Xcode and the [browser dependencies](../../../docs/agent-inspection.md#first-replay), use a new output folder. Compare the new native report with the archived one before interpreting the Web run. The browser test reads the archived reference.

```sh
mkdir -p target/unavailable
swiftc -parse-as-library reference/interaction/UnavailableReference.swift -o target/unavailable/native
target/unavailable/native > target/unavailable/native.json
diff -u evidence/verification/unavailable/swiftui.json target/unavailable/native.json
node ports/web/build.mjs target/unavailable/web
node site/scripts/test-unavailable.mjs target/unavailable/web > target/unavailable/current.jsonl
```

To test an extracted package, pass its `glassloom-web` directory in place of `target/unavailable/web`. To collect the previous measurements, use the Web build from `b124261e1` and append `--baseline`. This records failures of the new focus and layout checks.
