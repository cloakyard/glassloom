# Resting selections and slider end stops

The [shared switch and picker controller](../../../ports/web/selection-motion.mjs) stops solving travel when the face reaches its exact target with zero velocity. Lift and tint continue on their own clocks. A face passing through its target on a reversal still carries velocity.

The [range controller](../../../ports/web/slider.mjs) keeps the first native write so the browser records a dirty value. After the first edit, if the requested string matches both the native field and the current preview, the controller can skip the assignment. An overrun still feeds the elastic rail. The browser still resolves fractional and stepped requests.

## Work per replay

On December 30, 2026 the paired Playwright tests compared `ec873ef9f` with those two changes on an Apple M2 Max running macOS 27.3.1 (26C91). Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 used a 390 × 844 CSS px viewport at 2×, left-to-right and right-to-left text, standard and reduced motion, and synthetic touch. Across the three browsers, all **32,400 samples in 96 trials** matched the earlier build.

| Operation | Before | After | Fewer calls |
| --- | ---: | ---: | ---: |
| [Native range assignments](thumb-lift.paired.jsonl) | 2,184 | 1,740 | 20.3% |
| [Switch exponentials](thumb-lift.paired.jsonl) during contact, release and binding changes | 5,580 | 4,980 | 10.8% |
| [Picker exponentials](picker-motion-work.paired.jsonl) during contact and release | 5,124 | 4,740 | 7.5% |
| Picker exponentials during host changes | 888 | 888 | 0% |

The [thumb replay](../../../site/scripts/test-thumb-lift.mjs) uses 10 ms steps. It holds for 650 ms, crosses the rail, reverses twice and releases or cancels. The switch also receives four activations and a pair of host changes between paints. Checks include geometry, lift, native values, rail style, changes, invalidations and frame requests. Every range retained its first write at 50. The 1,716 range input events kept the same delivery order.

The [segmented picker](../../../site/scripts/test-picker-motion-work.mjs) runs at virtual 60 and 120 Hz. Checks cover focus, accessibility selection, emphasis, stretch and lens bounds. The exponential counts include all JavaScript calls to `Math.exp` in each instrumented interval, including the other springs.

## Timing and display limits

The [switch batch benchmark](../../verification/thumb-lift/rail/measure.mjs) showed **no consistent timing improvement**. Two runs per browser each discarded four warmup pairs and alternated order for 16 measured pairs. Every batch ran 54,144 callbacks for 32 controls at a virtual 120 Hz. Other development tasks ran concurrently.

| Browser | [First run](first.jsonl), median ms before → after | [Second run](second.jsonl), median ms before → after |
| --- | ---: | ---: |
| Chromium | 52.30 → 52.45 | 53.65 → 52.00 |
| WebKit | 75 → 75 | 75 → 76 |
| Firefox | 101 → 101 | 100.5 → 99.5 |

These times include synchronous binding and DOM work. They exclude rendering and presentation. In a [separate submission check](submission.json), Chromium used hardware WebGPU and WebGL 2 on this Mac. The [test](../../../site/scripts/test-control-cadence.mjs) inspected the first submission of each active tick across five controls, both appearances, phone and tablet viewports and virtual 60 and 120 Hz. All 1,744 active ticks used current styles. All 96 additional switch and picker handoff ticks did too. Each of the 80 final idle checks had no submission or pending callback. Physical mobile touch, GPU execution time and display latency remain unmeasured here.

## Replay of SwiftUI input

The [recorded contacts](../../interaction/apple-27/sliders/README.md) came from XCTest on iOS and iPadOS 27.3 simulators. At virtual 15, 30 and 60 Hz each engine matched the native selection in 24 switch and 24 picker trials. With delivered pickup and delivered momentum enabled, all 32 slider strokes per engine landed within 0.5 pt of both the settled binding and the next press at each rate. At 60 Hz the mean errors were 0.500 pt at lift and 0.125 pt across 1,089 release samples. The default precise seek can differ by 21.572 pt after lift. The [summary](contacts.txt) keeps those modes separate.

## Repeat

Use Node with the site dependencies and Playwright browsers installed. The original comparison used Node 26.15.1 and Playwright 1.66.1. The contact and hardware tests used `glassloom-eedb384736b936bc`, built from the baseline plus the two changes above.

```sh
previous=$(mktemp -d)
git archive ec873ef9f -- ports/web | tar -x -C "$previous"
node site/scripts/test-thumb-lift.mjs ports/web "$previous/ports/web"
node site/scripts/test-picker-motion-work.mjs ports/web "$previous/ports/web"
node evidence/verification/thumb-lift/rail/measure.mjs "$previous/ports/web" ports/web
node site/scripts/test-control-cadence.mjs --hardware
for engine in chromium firefox webkit; do
  node site/scripts/replay-control-input.mjs evidence/interaction/apple-27/sliders "$engine" --delivered-landings
done
```
