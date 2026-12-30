# Holding a tab while leaving Search

The [first](../repeats/one/lens.csv) and [second](../repeats/two/lens.csv) iPadOS 27.3 recordings each end with a 300 ms press on Listen. Both used the same [SwiftUI fixture](../../../../../../reference/search-tabs/SearchBackTests.swift) on separate iPad A16 simulators in light appearance, portrait, 820 × 1180 pt at 2×. Xcode 27.3 drove XCTest on macOS 27.3.1. The field and keyboard stayed closed.

The [hold test](../../../../../../site/scripts/test-search-hold.mjs) feeds the third take of each recording into the [tablet replay](../../../../../../site/scripts/test-search-tablet.mjs). Playwright taps Search and then Guide, the corresponding destination in Coastline. Between the trusted pointer events, the replay advances the press and marker clocks at each movie timestamp. It infers a hold of 298.3 and 283.3 ms from the first lettering change to the last detached Search button. Unresolved edges advance the clock but do not supply measurements.

## Baseline

In `glassloom-ee23b82b94815bfd`, [WebGPU and WebGL 2](baseline-hardware.json) both showed **excess width during travel** even though the finger remained down. At x 350 the visible SwiftUI contours spanned 84.4 and 85.2 pt. The Web draws spanned 91.76 and 91.91 CSS px. These samples isolate the stretch before release from the subsequent contraction.

| Position or event | SwiftUI | Live Web | Opaque Web |
| --- | ---: | ---: | ---: |
| Width at x 410 | 68.77–69.78 | 74.50–74.51 | 67.28–67.30 |
| Width at x 310 | 103.50–105.09 | 111.13–111.17 | 86.02–86.05 |
| Widest held sample | 114–116 | 112.58–112.71 | 87.02 |
| Time to widest sample in ms | 180–185 | 215–218.3 | 263.3–266.6 |

Widths use one CSS px per point. Each trajectory crosses eight centers from x 450 to 310 at 20 pt intervals. The test interpolates between neighboring poses on the first crossing of each center. Across 16 crossings the mean absolute width error was 6.11 pt for both live renderers, with a 9.72 pt maximum. The [opaque fallback](baseline-opaque.json) generally erred in the opposite direction. Its mean was 5.68–5.69 pt and its largest miss was 19.07 pt. The two live draws at lift still spanned 102.19 and 104.11 pt, against 96 and 102 in SwiftUI.

Chromium 161.0.8219.4 used Apple M2 Max hardware with WebGPU and ANGLE Metal. Chromium, Firefox 162.0.1 and WebKit 27.2 also ran without GPU APIs. Geometry comes from the stronger of the submitted bevel and plate layers by opacity, or from the transformed CSS face in opaque mode. The landing scores cover 55 native poses with both edges resolved more than 66.7 ms after inferred lift. Both holds finished at x 304.5 with width 81.

## Width during a hold

On `glassloom-8bb8b2bd99fa8b2d` the [WebGPU and WebGL 2 draws](hardware.json) both averaged **0.75 pt** absolute width error at the same 16 positions, down from 6.11 pt. The peak fell from 9.72 to 2.81 pt. [Opaque rendering](opaque.json) kept the smaller highlight and the same errors.

| Hold | SwiftUI peak time | Previous Web | Current Web | SwiftUI width | Current Web width |
| --- | ---: | ---: | ---: | ---: | ---: |
| One | 180 ms | 215 ms | 180 ms | 114 pt | 114.80 pt |
| Two | 185 ms | 218.3 ms | 185 ms | 116 pt | 114.83 pt |

These are the widest sampled poses. Between-frame timing is unknown. The first hold still released at width 102.19 against SwiftUI’s 96 pt. The second released at 104.11 against 102 pt. The [later contraction study](release/README.md) compares these holds, a third 300 ms hold and two longer holds through 200 ms after lift. Other label widths still need native comparisons.

The [ordinary tab test](../../../../../../site/scripts/test-tab-landing.mjs) also checks the 49 to 81 pt switch with no Search handlers, in both layout directions. It skips intermediate paints and checks width during travel, at the crest and after contraction in Chromium, WebKit and Firefox.

## Tablet touch when GPU APIs are unavailable

The [previous package](no-gpu-before.json) painted just the CSS press. In the [revised package](no-gpu.json) the CSS face also follows the same pressure, spread and shoulder motion as the live lens. The shared calculation leaves tab bounds unchanged. Explicit opaque mode, reduced transparency and forced colors retain the compact highlight. The projection stops under reduced motion.

The packages differ only in `surface.mjs` and `dock-lens.mjs`. The same two 300 ms recordings above supplied 16 crossings per browser. The [hold test](../../../../../../site/scripts/test-search-hold.mjs) used Playwright touch with WebGPU and WebGL 2 unavailable on macOS 27.3.1 at 820 × 1180 CSS px and 2×. Errors are absolute differences in width at matched positions.

| Browser | Previous mean / maximum | Revised mean / maximum |
| --- | ---: | ---: |
| Chromium 161 | 5.69 / 19.07 px | 0.75 / 2.81 px |
| Firefox 162 | 5.68 / 19.06 px | 0.75 / 2.83 px |
| WebKit 27.2 | 5.69 / 19.07 px | 0.75 / 2.79 px |

The largest previous miss was at x 310 in take two. SwiftUI measured 105.09 pt between frames 718 and 719, while the previous CSS highlight never exceeded 86.68 px anywhere in the hold. Changing the clock origin could not account for that difference. Both revised peaks occurred on the same sampled frames as SwiftUI, at 180 and 185 ms from inferred down, compared with 230 and 235 ms previously.

The [tablet replay](../../../../../../site/scripts/test-search-tablet.mjs) now lets pending paints finish before replacing the frame clock. It checks reduced transparency separately. For the two original short taps, all 23 CSS center and width samples in each browser came within 0.03 px of the [submitted WebGPU geometry](../landing/transit-hardware.json). This includes a tradeoff at frame 576. The center error against SwiftUI grew from 51.35 to 53.06 px at 30 ms on the second tap. The [two input clocks](../clock/README.md) still leave early alignment uncertain.

Chromium also checked 81 × 44 px tab targets and center hits through hold, drag and reversal, normal and reduced motion. The rail, dock and marker had visible overflow. These tests cover geometry in the light portrait fixture. They do not establish displayed frame pacing, physical touch latency or optical equivalence on a solid background.

### Suspending during a drag

A surface without a GPU can still have a raised tab even though its canvas is hidden. The [hold test](../../../../../../site/scripts/test-search-hold.mjs) uses a browser touch on the Route tab, moves to Saved and suspends the surface, then resumes and removes its backdrop. On macOS 27.3.1 in Chromium 161 with both GPU APIs disabled, the earlier `glassloom-19e3a789fdfdde8e` retained a 1.064× horizontal scale and a 0.70 px translation at suspension. On `glassloom-a76b965ed64a379d` both inline properties cleared synchronously, returned on resume and cleared again on backdrop removal and cancellation. The controller keeps its input and tab selection. This check measures cleanup, not device sleep or hardware recovery.

## Interrupted drag

A second Chromium pass uses browser-routed touch with the normal browser clock. Hold Guide for 300 ms, drag right to Saved, reverse to Route and cancel. The moving face must reach within 16 px of each destination while the Guide selection, Search results and Back focus persist. Re-grip Guide during the return to Search, repeat the drag and lift. Only Route should activate, once, with focus and the final lens on Route.

The old marker edges at the second pointer-down must agree within 0.05 px with the new animation's first keyframe. The stretched face width at that origin must agree within 0.1 px. Reading the first keyframe accounts for any time the new animation has advanced during event delivery. With reduced motion, each step must snap to the destination without starting a marker animation. Both paths passed on all three rendering modes.

The drag and re-grip have no matching SwiftUI recording yet. The tests do not measure displayed pixels, physical touch latency, presentation cadence, keyboard interaction, landscape or dark appearance.

## Reproduce

With the site's Playwright browsers installed, point `GLASSLOOM_WEB_PACKAGE` at an extracted preview. Omitting it builds a temporary package. The second command requires hardware WebGPU and WebGL 2 in Chromium.

```sh
node site/scripts/test-search-hold.mjs opaque.json
node site/scripts/test-search-hold.mjs --hardware hardware.json
```
