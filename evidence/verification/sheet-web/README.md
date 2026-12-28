# Catching a Web sheet during opening and recoil

Grabbing an opening sheet and moving up 8 CSS px moved its edge as far as 329 px with the default pull limit. The moving sheet could start farther from its resting position than a user could pull it. The first drag sample reapplied resistance to the entire opening distance.

The [controller](../../../ports/web/presentation.mjs) now carries the visible edge with the finger on the way back. Resistance applies to new outward travel. Returning inside the stops resets that allowance. The sheet also keeps the selected height when a shorter viewport temporarily makes two heights coincide.

## Results

The [replay](../../../site/scripts/test-sheet-interruptions.mjs) mounted a real modal sheet in Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 on macOS 27.3.1 (26C91), Apple M2 Max, December 28, 2026. Each browser used 402 × 874 and 820 × 1180 CSS px viewports at 2× with touch enabled. Both light and dark appearances ran with standard and reduced motion, giving 24 cases per build.

The table shows upward travel in CSS px from a synthetic touch on the visible grip. We paused the opening animation at 40 ms or the return spring at 20 ms. Reduced motion skipped these animations.

| Gesture | [Before](before.json) | [After](after.json) |
| --- | ---: | ---: |
| 8 px during opening, compact | 156.32–156.33 | 8 |
| 8 px during opening, tablet | 328.92 | 8 |
| 8 px during opening with pull disabled, compact | 230.86–230.87 | 8 |
| 8 px during opening with pull disabled, tablet | 416.83 | 8 |
| Continue to 48 px during opening, both widths and limits | 161.40–416.83 | 48 |
| 8 px during recoil, both widths | 4.68 | 8 |

Reversing through the starting point after crossing back into range respected the 112 px limit. Setting the limit to zero prevented fresh overtravel. Cancelling the drag restored the original stop without a change callback. A 42 px pull from rest still moved the edge about 30.55 px with standard motion and zero with reduced motion.

With stops at 280, 460 and 700 px, shrinking the viewport to 380 px clamped both upper stops to 364 px. In all 24 earlier cases this emitted a spurious 460 px selection and lost the 700 px height. In all 24 revised cases the rendered and accessible heights followed the 364 px limit and returned to 700 px silently. A second resize interrupted a live 150 px mouse drag. A stale release and fresh tap left the selection intact. Down selected the next distinct stop once. Escape restored focus to the opener.

Across 37 successive moves per case, reads of `visualViewport.height` dropped from 888 to zero. The replay counts calls to the native getter during the moves only. The grip reads its bounds at pickup and both viewport resize listeners cancel a drag. Frame delivery, energy use and physical latency remain unmeasured.

The replay also checks a release that arrives **before** the resize event. After the 700 px stop was clamped to 364 px, we restored the viewport height during a stationary touch. In Chromium at `9a7eb7145`, lifting the finger selected 280 px and emitted an extra change. The controller now checks the current bounds before committing. All 24 cases kept 700 px with no extra callback on a stationary release and a 60 px pull, both immediately and after resize. These extra assertions use a synthetic viewport getter and touch events.

## SwiftUI comparison and limits

The [SwiftUI catalog](../../../reference/catalog/GesturePage.swift) binds a 280 pt detent and a large detent. The [XCTest sequence](../../../reference/catalog/CatalogTests.swift) checks return after a 42 pt pull, then expansion after an upward drag of 55% of the window height. The existing [iPhone](../../interaction/apple-27/catalog/0.3/sequence/iPhone.json) and [iPad](../../interaction/apple-27/catalog/0.3/sequence/iPad.json) runs used simulated touch on iOS and iPadOS 27.3 (24C64).

We replayed those two distances with browser-routed emulated touch in Chromium and mouse input in Firefox and WebKit. In all 24 cases per build the Web grip returned to its original position, then rose 420 px to the configured 700 px stop with one change. The Web stops and input speeds differ from SwiftUI. The native checks establish settled behavior only. Catching the moving edge and shrinking the viewport are Web regression cases. Physical touch, tablet trackpad handoff, a real software keyboard, screen reader speech, optical fidelity and native interruption timing remain unverified.

## Repeat

With the site's dependencies and Playwright browsers installed, run from the repository root. The optional first argument accepts the versioned module folder from an extracted Web ZIP. For the earlier result, the five imported source files matched `d86152e9c` byte for byte.

```sh
node site/scripts/test-sheet-interruptions.mjs
previous=$(mktemp -d)
git archive d86152e9c ports/web | tar -x -C "$previous"
node site/scripts/test-sheet-interruptions.mjs "$previous/ports/web" --baseline
```
