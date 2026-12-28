# Tab selection animation setup

[The tab dock](../../../../ports/web/editor-dock.mjs) gives the browser fewer keyframes once the selection slows. In each browser the [comparison](results.json) counted **978 keyframes, down from 1,958** across 45 motions. A 227 px switch matching the return from Search to the first tab took 28 instead of 49. A one-slot switch took 23 instead of 45. Each animation kept its original duration. The analytical velocity matched the earlier build at every sampled point.

## Time per operation

On December 28, 2026, we ran the [Playwright comparison](../../../../site/scripts/measure-tab-glide.mjs) on an Apple M2 Max with macOS 27.3.1 arm64. The two unpacked Web builds were `glassloom-5c8637166b952d8e` and `glassloom-2c622574bd9284a8`. Values are median microseconds per operation across nine batches, alternating which build runs first after one warm-up batch each. The report keeps each batch average. Timing varies with host load and browser timer precision.

| Browser | Create and cancel, before → after | Mounted tab interaction, before → after |
| --- | ---: | ---: |
| Chromium 161.0.8219.4 | 111.7 → 59.2 | 430 → 367.5 |
| WebKit 27.2 | 83.3 → 50 | 850 → 700 |
| Firefox 162.0.1 | 216.7 → 125 | 950 → 800 |

Mounted interaction medians fell by 14.5–17.6% in this run. Other release tests were active on the host. Some batches took longer on the new build, including one Firefox batch averaging 1,825 µs per interaction. This run leaves worst-case performance open.

The first measurement constructs and cancels 120 Web Animations per batch on attached markers. It cycles through a Search return, near, far and wide switches. The test adds an export of the private animation function to a separate module response in memory.

The second measurement uses the unmodified public entry of each package and a mounted four-tab bar. Each batch dispatches 40 synthetic touch interactions between the two outer tabs at 820 × 1180 CSS px and 2×. The timer includes hit testing, pointer down, a layout read at 16 ms, lift at 66 ms, completion and a final layout read. The animation clock advances manually. Each tap must commit exactly once, settle in the target slot and stop requesting frames. These timings exclude mount, GPU rendering and presentation. They do not measure device latency or SwiftUI speed.

## Checking the path

Each engine sampled 5,828 positions at 2 ms intervals. The largest differences between builds stayed below 0.026 CSS px for center and 0.034 px for width and either edge. The test covers reversals, zero center travel, launches from rest through the speed limit, two drag returns with a following lens and distances around both spacing thresholds. It checks that zero duration and subthreshold travel skip animation, and rejects invalid durations and reversal impulses. On the single-spring paths the new edge positions were within 0.033 px of the analytical curve.

The spacing rule uses the remaining distance in CSS px. With time measured in spring time constants and initial speed divided by angular frequency between zero and one, the absolute fourth derivative of the critical response is at most three times the remaining distance. For an interval of length `h`, this bounds the cubic Hermite interpolation error by `remaining × h⁴ / 128`. The original quarter steps continue above 32 px. At or below 32 px the interval doubles, then doubles again at 2 px. Each widened interval contributes at most 1/64 px of interpolation error before the existing final snap and browser rounding. The last key keeps its original finish time, with its endpoint set to the destination and its final speed set to zero.

## Repeat

Install the site's dependencies and Playwright browsers. From the repository root, pass the two unpacked Web folders in chronological order.

```sh
node site/scripts/measure-tab-glide.mjs path/to/earlier/glassloom-web path/to/new/glassloom-web > results.json
```
