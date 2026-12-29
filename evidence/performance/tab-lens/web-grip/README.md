# Steady tab holds and diagonal lifts on the Web

A resting selection now waits for 3 CSS pixels of horizontal travel before following the pointer. A new tab keeps its switch glide until 6 CSS pixels of horizontal travel. A vertical movement cancels only when it exceeds 6 CSS pixels and dominates horizontal travel before the drag starts. The [dock](../../../../ports/web/editor-dock.mjs) makes this decision once per grip, including when the decisive position arrives inside a packet or at lift. The [contact handler](../../../../ports/web/contact.mjs) leaves the default axis rules unchanged for other controls.

## Input and work avoided

The [browser test](../../../../site/scripts/test-tab-grip.mjs) compared `250e72321` and `10ead7d38` on macOS 27.3.1. Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 gave the same [counts](results.json) in each engine. Synthetic touch, pen and mouse events covered both directions at 390 and 820 CSS pixels, with and without reduced motion.

| Per engine | Earlier | Revised |
| --- | ---: | ---: |
| Correct decisions in 576 boundary and cancellation tests | 288 | 576 |
| Grips tracking at 3 px after a quiet hold, out of 24 | 8 | 24 |
| Invalidation calls during 2,880 small movements | 1,396 | 0 |
| Bar and button rectangle reads during those movements | 928 | 0 |

The old recognizer cancelled at exactly 6 px of vertical movement and on a diagonal tie. The boundary tests deliberately target these cases. Each quiet hold starts on the selected tab. After the lift spring settles, the test moves up to 2 px horizontally and 5 px vertically every 8 ms of virtual time. Counts cover the movement interval alone. The test checks the next drag, cancellation and stale lift separately. Invalidation calls measure requests for a repaint. They do not measure CPU time, presented frames or battery use.

## SwiftUI comparisons

Ten archived XCTest runs on the iPhone 17 and iPad (A16) simulators with iOS and iPadOS 27.3 (24C64) supplied 1,480 gestures in light and dark appearances. Each engine matched all final selections and all 1,120 expected change callbacks without an early commit. The [results](results.json) identify each source by SHA-256 over the 37 original gesture JSON files concatenated in numerical order per device and appearance. These paths check established contacts. The boundary cases above test the [shared Rust behavior](../../../../crates/glassloom/src/navigation/lens.rs) without a device recording of those exact movements.

The [return study](../../../interaction/apple-27/tabs/return/captures.json) also supplied four simulator movies. The [motion comparison](../../../../scripts/measure-tab-drag.py) paired SwiftUI rim measurements with the WebKit lens at matching contact positions. Numbers are mean absolute errors in points. Counts exclude unmatched frames and ambiguous positions.

| Movement | Matched positions | Center, earlier → revised | Width, earlier → revised |
| --- | ---: | ---: | ---: |
| iPhone sweeps | 732 / 806 | 2.822 → 2.821 | 1.989 → 1.990 |
| iPad sweeps | 812 / 854 | 2.932 → 2.929 | 6.396 → 6.393 |
| iPhone turns and continuations | 241 / 258 | 6.650 → 6.650 | 5.232 → 5.232 |
| iPad turns and continuations | 224 / 252 | 5.413 → 5.413 | 5.919 → 5.919 |

Sweep differences are under 0.01 pt in aggregate, including a 0.001 pt increase in phone width error. Center error during turns remains visible. With delivery delayed by up to 80 ms, the 75 comparable iPad release samples still average 10.771 pt of center error. The remaining 54 release samples lack a comparable queued pose. Physical scrolling, touch latency and presentation timing still need device checks.

## Repeat

Run with the site dependencies and Playwright browsers installed. The optional module directory accepts the versioned folder from an extracted Web package.

```sh
set -e
work=$(mktemp -d)
git archive 250e72321 ports/web shaders | tar -x -C "$work"
node site/scripts/test-tab-grip.mjs "$work/ports/web" --baseline
node site/scripts/test-tab-grip.mjs
node site/scripts/test-tab-landing.mjs
```

For the recorded gestures, use [the turn workflow](../../../interaction/apple-27/tabs/turns/README.md#repeat-the-comparison) and run `site/scripts/replay-tab-input.mjs` in both checkouts. Repeat the WebKit drag command with `--queued` after `--drag` and a separate output path. Pass the two additional traces to `scripts/measure-tab-drag.py` with `--turns --queued EARLIER CURRENT`. The original movies and raw XCTest archives stay outside the checkout.
