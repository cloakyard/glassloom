# Reordering Web glass without remounting controls

Changing the drawing order of 24 buttons preserved their capsule outlines and kept keyboard focus on the first button. The [surface](../../../ports/web/surface.mjs) now tracks the unique elements in the layer stack. Only a new target needs both content and border box observations. Several layers can use one control. The last default layer to leave restores that control’s original inline corners and their CSS priorities.

## Visible behavior

The [browser replay](../../../site/scripts/test-surface-lifetime.mjs) ran the default glass layer on 24 real buttons with the solid fallback. It exercised scripted focus, repeated invalidation, a rotating layer array, replacement on the same element, two owners of one target and the last owner leaving and rejoining. Tests ran on December 30, 2026, on macOS 27.3.1 (26C91), Apple M2 Max, in headless Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. Every engine produced the same counts.

| Work and state per engine | [Previous](before.json) | [Current](after.json) |
| --- | ---: | ---: |
| Radius assignments in 32 explicit redraws | 768 | 0 |
| Radius assignments in 24 reorders | 576 | 0 |
| ResizeObserver registrations in those 24 reorders | 1,152 | 0 |
| Retained keyboard focus | Yes | Yes |
| Capsule still applied immediately after one of two owners leaves | No | Yes |
| Last owner restores uneven corners and the original priority | No | Yes |
| Replacing a layer then destroying the surface restores the original 7 px radius | No | Yes |

The replay counts JavaScript calls. A browser can already discard same-value assignments internally. Both runs still painted 32 redraws and 24 reorders. The test changed padding alone, then changed width and padding together to hold the content width constant. Each change triggered a repaint. Resizing the retired button produced none. Rejoining subscribed to both boxes on the one returning element. An application edit to the active radius was corrected on the next draw. Its unrelated width change survived teardown.

## Live pixels

The [paired rendering replay](../../../site/scripts/compare-surface-capsules.mjs) loaded both extracted builds in vertically stacked regions in the same Chromium page with a striped backdrop and overlapping default capsules. It swapped paint order, resized one retained target to compact and tall sizes, replaced its layer, then restored the original layout. The three changes produced distinct compositions. Replacing the layer kept the same pixels, and returning to the original order and size recovered the starting image.

All **1,966,080 RGBA pixels** across [24 frame pairs](capsules.json) matched the preceding build. WebGPU used the Apple Metal adapter and WebGL 2 used ANGLE Metal on the M2 Max. Each backend ran in light appearance at 1× and dark appearance at 2×. The comparison checks each backend against its own prior output. This is a script-driven regression check. It does not establish visual equivalence between backends or measure a new SwiftUI target.

## Synchronous browser work

[Paired measurements](timings.json) came from a [separate run](../../../site/scripts/measure-surface-lifetime.mjs) without style or observer instrumentation. In each browser, both builds loaded in the same page on independent controls. After a quarter-batch warm-up, the replay alternated which build ran first across 12 pairs. Each table entry is the median elapsed time in milliseconds for an entire batch.

| Browser | 4,096 presentations of all 24 layers | 8,192 stack reorders |
| --- | ---: | ---: |
| Chromium | 21.8 → 18.9 ms (13.3% less) | 28.45 → 11.7 ms (58.9% less) |
| Firefox | 35 → 16 ms (54.3% less) | 42 → 37 ms (11.9% less) |
| WebKit | 63 → 14 ms (77.8% less) | 25 → 10 ms (60.0% less) |

The current ZIP took less elapsed time in each of the 72 pairs. Other development tests were running at the same time. The paired results describe this machine and workload.

Presentation here calls each layer’s JavaScript `present()` hook. Each reorder passes an existing array to `setLayout()` in a new order. The timed loops finish before the next browser frame. This isolates script and DOM work. GPU drawing, physical touch latency, display intervals and frame rates remain unmeasured.

## Repeat

Extract each [development ZIP](../control-usage/README.md#web) and point the two variables at its module directory. The previous build came from commit `11c558536`. Use the repository’s site dependencies and Playwright browsers.

```sh
node site/scripts/test-surface-lifetime.mjs "$PREVIOUS_MODULE_DIR" --baseline
node site/scripts/test-surface-lifetime.mjs "$CURRENT_MODULE_DIR"
node site/scripts/measure-surface-lifetime.mjs "$PREVIOUS_MODULE_DIR" "$CURRENT_MODULE_DIR"
node site/scripts/compare-surface-capsules.mjs "$PREVIOUS_MODULE_DIR" "$CURRENT_MODULE_DIR"
```
