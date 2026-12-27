# Web pressure during a drag

A drag can keep moving a lens long after it has finished rising. The [shared Web response](../../../ports/web/spring.mjs) can now reuse a settled lift until the next turn. For a capped lens, it can also reuse full lift through the hidden part of a spring overshoot. If the lens will dip back into view, the controller keeps requesting frames. Release and re-grip still sample the original position and velocity at the input timestamp.

The [offline replay](replay.mjs) compared `67391047d` and `fbc786f87` with Node 26.15.1. **All 47,490 readings matched exactly** in lift, animation tick and whether another tick was requested. The [recorded-input counts](results.json) cover 256 contacts at two simulated display rates.

| Pressure response | Contacts | Solves at 60 Hz, before → after | Solves at 120 Hz, before → after |
| --- | ---: | ---: | ---: |
| Tab plate | 216 | 17,940 → 7,961 | 29,423 → 15,055 |
| Media slider | 32 | 2,399 → 1,741 | 4,160 → 3,437 |
| Switch | 8 | 372 → 187 | 556 → 347 |
| Total | 256 | 20,711 → 9,889 | 34,139 → 18,839 |

Each solve is one positive-time spring evaluation, including the look-ahead for a visible dip and the sample at release. The combined count fell 47.6%. This measures one pressure response per contact. It does not estimate frame time, browser throughput, GPU work or visual agreement with SwiftUI.

## Inputs and limits

The timestamps come from XCTest touches on iOS and iPadOS 27.3 simulators, both appearances. The [five tab studies](../../../scripts/check-tab-releases) supply delivered contact clocks. The [control recordings](../../interaction/apple-27/sliders/README.md) and [repeat](../../interaction/apple-27/sliders/repeat/README.md) supply switch and slider input clocks. The replay starts each contact at rest, wakes on input, groups moves before the next tick and continues sampling while pressure is active. It uses the default touch spring for each role. It excludes horizontal following, binding changes and the other tab layers. A separate fixed-seed check matched 780,000 reads across 60,000 synthetic contacts including interruptions, cancellation, high bounce and resets.

The [browser replay](../../../site/scripts/replay-control-input.mjs) ran the 48 control gestures on `glassloom-8bb383e51bd21017` in Chromium 161, Firefox 162 and WebKit 27.2. Batching changed neither position nor tint at the measured frames. With delivered pickup and momentum enabled, all 32 slider strokes landed within 0.5 pt. The default precise seeker still differs from SwiftUI by up to 21.57 pt on fast releases.

The [queued tab comparison](queued.json) used the same browsers and the [reversal recordings](../../interaction/apple-27/tabs/turns/README.md). In each engine both builds matched 148 selections and 112 change callbacks. The two builds returned identical geometry at 8,671 readings per engine. The same 1,069 readings fell inside the simulated queue and remained unobserved. This checks browser geometry against the earlier build. Native optical differences remain.

## Reproduce from the repository root

```sh
set -e
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
study=evidence/performance/web-lift
git show 67391047d:ports/web/spring.mjs > "$work/before.mjs"
node "$study/replay.mjs" "$work/before.mjs" > "$work/replay.json"
cmp "$study/results.json" "$work/replay.json"
node scripts/check-springs-selection.mjs
```

With site dependencies and the Playwright browsers installed, repeat the separate browser check.

```sh
for engine in chromium firefox webkit
do
  node site/scripts/replay-control-input.mjs evidence/interaction/apple-27/sliders "$engine" --delivered-landings
done
```

To compare tab bounds, use the same [`--tab-turns` capture](../../../scripts/compare-touch) for each revision. The full raw captures are local. Run `node site/scripts/replay-tab-input.mjs "$capture" "$engine" "$output" --drag --queued` from each checkout, writing separate JSON files. Compare the arrays after removing only the `build` property from each appearance. The receipt hashes both appearances together in replay order using SHA-256 of Python's `json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()`.
