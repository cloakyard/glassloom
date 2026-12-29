# Search scope and suggestion comparisons

On December 29, 2026 an Apple M2 Max on macOS 27.3.1 (26C91) with Xcode 27.3 ran the [SwiftUI toolbar](../../../reference/interaction/SearchReference.swift) in light and dark at 2×. The native window received local mouse and keyboard events. The [browser test](../../../site/scripts/test-search-comparison.mjs) used Chromium 161, WebKit 27.2 and Firefox 162 with matching viewport size and scale. The dark Web runs requested reduced motion. Both native appearances used standard motion, transparency and contrast.

## What the scope highlight represents

In the [All launch](native/light/swiftui/focus.png) the active search adds a 36 pt scope strip. Clicking Water changes the [SwiftUI binding and results](native/light/swiftui/states.txt) from four places to two. In the [captured window](native/light/swiftui/water.png) All stays highlighted, as it did in the [earlier comparison](../search-parity/README.md). Starting the app with the Water binding already set [highlights Water](native/light/water/focus.png). This happened in both appearances.

Glassloom follows the binding after a switch. The selected radio, filtered rows and painted highlight all change together. The 20 px highlight occupied y = 60…80 at either launch and after switching. Each launch fill was within two sRGB channel levels of the SwiftUI sample. None of the six focus transfers to a replacement editor survived selection through a separate label in the previous controller. All six now do.

The native launch recorded 40 height and presentation samples at each focus or dismissal. The heights were already at their destinations in the first samples. The browser checks the equivalent layout on each action. This comparison does not time the compositor or require the desktop window itself to resize.

## Completions and focus

The test places the popup at the native 305, 47 pt origin. The first sequence follows the [19 search steps](../../../reference/interaction/search.steps). A second launch starts on Water and follows the first eight with [symbol-bearing suggestions](native/dark/water/second.png). SwiftUI uses a droplet and the test page uses a decorative character. The [Web example](../../../site/src/pages/showcase/search.astro) uses the same four landscapes as its result list. The comparison targets the selection and behavior, leaving artwork to the application.

| Check across both appearances in all three browsers | [Earlier](before.json) | [Revised](after.json) |
| --- | ---: | ---: |
| Largest distance between the DOM row center and SwiftUI selection center | 18.2 pt | 0.023 pt |
| Custom option instances in the second sequence | 0 | 72 |
| Scope label transfers preserving the host's new editor | 0/6 | 6/6 |

All 162 Web states matched the corresponding SwiftUI query, scope, count and presentation. Both selected rows and their reversals matched all four sampled highlight edges within 1 pt across 48 frames. The test measures that blue area separately from DOM bounds. Earlier system highlight colors did not always register in the blue mask. The center comparison therefore uses real row bounds in both runs. Web uses a slightly deeper blue to maintain at least 4.5∶1 contrast with white text. A completion produces one callback in Glassloom. SwiftUI produced two for Lagoon.

The [controller](../../../ports/web/search.mjs) accepts an optional synchronous `renderSuggestion(item, document)` that returns fresh, noninteractive DOM content or text. Returning null or undefined uses the plain name. Selection, accessible names and completion continue to use the record itself. Add `class="gl-search-scopes"` to the labeled radio group and `class="gl-suggestions"` to its sibling listbox. The keyboard test covers native radio Tab traversal, arrow changes, disabled scopes and focus transfer. A renderer that destroys the control cannot publish the previous options.

On emulated touch at 320 px, 200% text and both reading directions, all six samples kept at least 44 px in both dimensions without horizontal overflow. Tests include tapping nested content, refreshing before a delayed activation, keyboard changes during selection and dismissal. The separate [handoff replay](../search-handoff/README.md) passed 180 cases. Physical touch, tablet trackpads, VoiceOver and Narrator speech, exact symbol drawing and live display timing remain unverified by this run.

## Repeat

Run the first command with site dependencies and Playwright browsers installed. An optional module folder selects an extracted preview. The baseline used revision `07f337315` and its earlier showcase label rules. The native commands need a foreground macOS window at 2×.

```sh
node site/scripts/test-search-comparison.mjs
work=$(mktemp -d)
git archive 07f337315 ports/web | tar -x -C "$work"
node site/scripts/test-search-comparison.mjs "$work/ports/web" --baseline
xcrun swiftc reference/interaction/{ControlRecording,SearchReference}.swift \
  -target "$(uname -m)-apple-macos26.0" -o "$work/reference"
head -8 reference/interaction/search.steps > "$work/water.steps"
for theme in light dark; do
  mkdir -p "$work/$theme/swiftui" "$work/$theme/water"
  STUDY_OUT="$work/$theme/swiftui" STUDY_THEME="$theme" \
    STUDY_STEPS=reference/interaction/search.steps "$work/reference"
  STUDY_OUT="$work/$theme/water" STUDY_THEME="$theme" \
    STUDY_STEPS="$work/water.steps" STUDY_WATER=1 STUDY_SYMBOLS=1 "$work/reference"
done
```

The archive keeps both complete event logs, launch conditions, presentation samples and the sampled frames. The original unselected and selected rows outside those frames can be recaptured with the same commands.
