# Moving the Web dock selection

On December 30, 2026 we compared Web builds `glassloom-3404ebfe8d5762c0` (855c9773c) and `glassloom-c17a41ea8074c9e2` on an Apple M2 Max with macOS 27.3.1 (26C91). The [shared projection](../../../ports/web/dock-lens.mjs) reuses the [surface](../../../ports/web/surface.mjs) style declaration for the current draw and reads each title once. It skips unchanged scale and translation assignments while checking that the host has left the projected values intact.

## Work during interaction

We measured tabs and dock pickers in headless Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. All pages used a 2× device scale and a 1.125× host transform.

| Operation across each sample | Before | After |
| --- | ---: | ---: |
| Bar computed style queries during 960 idle and 960 touch frames | 3,840 | 1,920 |
| Button title reads over the same frames | 7,344 | 5,760 |
| Scale and translation assignments during 2,304 mouse moves | 4,608 | 0 |
| Scale and translation assignments during 2,304 touch moves | 4,608 | 2,304 |

The [measurement probe](../../../site/scripts/test-dock-measure.mjs) ran 24 cases at 390 and 820 CSS pixels wide in both writing directions. [Before](measure-baseline.jsonl) and [after](measure.jsonl), each draw read three button rectangles. Shifting the labels by 0.375 CSS pixels inside the plate refreshed its artwork. Translating the host left the artwork intact.

The [pointer replay](../../../site/scripts/test-dock-pointer-work.mjs) ran 24 [mouse](work.jsonl) and 24 [touch](touch.jsonl) cases. Synthetic input crossed three slots, reversed twice and released over the third. Each replay used 96 moves spaced 1/120 s apart on a controlled clock. We tested adjoining and separated destinations in Light with left-to-right text and Dark with right-to-left text. Mouse runs used an 820 × 820 viewport and touch runs used 390 × 820.

All 5,328 samples matched the previous build on canvas fingerprints, lens bounds, magnification and opacity. Every touch move still changed the scale and repainted the ink beneath the moving selection. Mouse movement retained the same 216 repaints. While held still, each control recovered from an external transform change on the next draw, repainted a palette and title change, then restored the original artwork. Each gesture committed exactly once.

We repeated both gestures over a striped background in Chromium WebGL 2 with SwiftShader. All 1,776 composite readback fingerprints matched. Actual foreground texture uploads remained at 72 for [mouse](webgl.jsonl) and 768 for [touch](touch-webgl.jsonl) across eight cases each.

The measurement probe also verifies that both public layer callbacks still receive only bounds, scale and appearance, including when a host changes the corner radii.

## Simulator drags

Trusted XCTest drags exercised both builds in WKWebView with WebGL 2. Tabs and pickers expanded on contact, committed the last destination once and settled over it. The maximum distance between a marker edge and the corresponding button edge was unchanged on each simulator.

| Simulator | Host transform | Previous | Current |
| --- | ---: | ---: | ---: |
| [iPhone 17, iOS 27.3](iPhone-17.json) | 1.25× | 0.009 pt | 0.009 pt |
| [iPad A16, iPadOS 27.3](iPad-A16.json) | 2× | 0.312 pt | 0.312 pt |

Run [the comparison](../../../scripts/check-webkit-dock-scale) with `--regression` followed by the previous Web package, current Web package and a new output directory.

## Scope

The [Search replay](../../../site/scripts/test-tab-search.mjs) returned identical browser records for both builds, including gesture routing at 402 and 820 CSS pixels and all three [SwiftUI iPhone 17 reference traces](../../interaction/convergence/search-apple/) on iOS 27.3. The largest existing difference remained 36.2519 CSS pixels at 50 ms in one repeat. The [Reduce Motion checks](../../../site/scripts/test-search-reduced.mjs) passed in both directions in all three engines.

These measurements count browser API calls on controlled inputs. They do not measure device frame rate, physical touch latency or GPU throughput. Image comparisons use 32-bit fingerprints.

## Reproduce

With the site's dependencies and Playwright browsers installed, run from the repository root. You can substitute two versioned Web package directories for the module paths.

```sh
base=$(mktemp -d)
git archive 855c9773c ports/web | tar -x -C "$base"
node site/scripts/test-dock-measure.mjs "$base/ports/web" --baseline
node site/scripts/test-dock-measure.mjs ports/web
node site/scripts/test-dock-pointer-work.mjs ports/web "$base/ports/web"
node site/scripts/test-dock-pointer-work.mjs ports/web "$base/ports/web" --touch
node site/scripts/test-dock-pointer-work.mjs ports/web "$base/ports/web" --webgl
node site/scripts/test-dock-pointer-work.mjs ports/web "$base/ports/web" --webgl --touch
node site/scripts/test-tab-search.mjs --trajectory "$base/trajectory.json"
node site/scripts/test-search-reduced.mjs
```
