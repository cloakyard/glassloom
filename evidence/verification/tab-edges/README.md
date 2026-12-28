# Native tab edges and rapid selections

Dragging onto the edge of Notes used to preview Notes and then leave Today open. Starting there could scroll the page. During a mouse drag, a second device could tap the edge of Map and switch destinations before the mouse lifted.

Both native tab layouts now use the [same visible target](../../../crates/glassloom/src/navigation/lens.rs) for touch and mouse. The target includes the tab border. The glass stays inset, gaps remain outside the tabs, and a covering panel still blocks a release. A touch on the border now goes through the same ownership check as one on the label.

## Replay results

| Gesture | Earlier | Revised |
| --- | --- | --- |
| Drag the mouse from Today to Notes and tap Map’s border with a finger | [Map opens early](views-mouse-rim-owner-before-intruder-up.png) | [Today stays open](views-mouse-rim-owner-after-intruder-up.png) until mouse release selects Notes once |
| Drag from the edge of Today to the middle of Notes | [No preview](tabs-touch-rim-cross-before-preview.png) and a scroll starts | [The lens follows the touch](tabs-touch-rim-cross-after-preview.png) and release selects Notes |
| Lift at the edge of Notes | [Today stays open](views-touch-rim-release-before-final.png) | [Notes opens](views-touch-rim-release-after-final.png) |
| Drag along the border and return | [No moving lens](views-touch-rim-reverse-before-preview.png) | [Notes previews](views-touch-rim-reverse-after-preview.png), then the lens returns to Today. No selection callback fires |

Cancellation and replacing Notes with Draft during a drag both ended the preview. Restoring Notes before lift did not revive the old press. Three rapid mouse sequences already passed in both layouts. Clicking Map twice sent one callback. Clicking Map then Today sent two. Pressing Notes before the inspector painted Map preserved the second press until release.

The [18 new replay summaries](replays.json) include six border cases and three rapid sequences per layout. Each pair in `values` gives the zero-based destination and callback count at the corresponding stage. `centers` reports the horizontal midpoint of each moving lens in points. `focus` lists stages with keyboard focus on the grouped dock, the scene’s only tab stop. The flat scene has no keyboard stop. The screenshots show the inspector’s full viewport, which clips the top of the flat bar’s expanded lens.

| Scene | Earlier | Revised | Frames per run | Revised checks |
| --- | ---: | ---: | ---: | ---: |
| Flat tabs | 12/18 | 18/18 | 136 | 1,099 |
| Grouped dock | 26/32 | 32/32 | 279 | 2,694 |

The earlier run made 3,791 checks. Two additional checks ran on the selected flat bar after the edge releases began working. The full Mac suite passed 30,022 checks in 390 scenarios across 3,124 frames.

## Conditions and repeatability

On December 28, 2026, the [Mac inspector](../../../docs/agent-inspection.md#inspect-native-controls-on-macos) replayed GPUI mouse events and synthetic direct contacts on macOS 27.3.1 (26C91), Apple M2 Max, Metal, Dark, 360 × 200 pt at 2×, simulated activation in a hidden window, standard motion, transparency and contrast. The edge was at y = 1 pt on flat tabs and 163 pt on the grouped dock. The same inspector probes ran with the tab lens from `d86152e9c` and with the revised lens.

```sh
python3 scripts/inspect-macos.py suite native/tabs --jobs 4 --capture frames
python3 scripts/inspect-macos.py suite native/views --jobs 4 --capture frames
python3 -m unittest scripts.test_inspect_macos.Inspection.test_tab_edges_and_rapid_clicks
```

The Rust unit test checks reduced-motion stepping for both inputs, the half-open edge and the gap. This round did not exercise the system Reduce Motion setting, physical touch, assistive technology, Windows, Linux or equivalent SwiftUI sequences. The [existing SwiftUI comparisons](../tabs/README.md) cover other interactions.
