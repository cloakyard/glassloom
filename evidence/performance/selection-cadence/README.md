# Catching a moving selection

A switch or segmented picker can already be travelling when a finger touches it. A keyboard or host change starts a CSS animation without waking the surface. Previously the [shared motion controller](../../../ports/web/selection-motion.mjs) saw the pending animation callback and skipped the optical wake. On the next tick the surface missed the first lift. Subsequent draws sampled the previous position.

The control now keeps its queued callback and asks the surface to follow it immediately. A [switch](../../../ports/web/switch.mjs) also checks the destination already tracked by that controller before scheduling a refresh. A form reset still schedules a read after the browser has restored its native value. Subsequent changes to the checked default update the visual rail too.

## Observed results

December 29, 2026 on macOS 27.3.1 (26C91), ARM64. The [before](before.json) and [after](after.json) checks mounted the real controls in headless Chromium 161, Firefox 162 and WebKit 27.2. Each used a 390 × 844 viewport at 2×, both reading directions, simulated 60 and 120 Hz and synthetic touch. The [scheduler test](../../../site/scripts/test-selection-cadence.mjs) models the surface callback using the control's invalidation and frame requests. It checks the first three ticks after each catch, with 0, 1, 4 or 8 previous animation ticks.

| Observation | Before | After |
| --- | ---: | ---: |
| Same-tick lift samples across 96 catches | 0/288 | 288/288 |
| Control callbacks across 1,440 unchanged switch refreshes | 1,440 | 0 |
| Correct rail after reset and a new checked default | 0/12 | 12/12 |
| Accidental commits during cancellation | 0 | 0 |

The [live queue test](../../../site/scripts/test-control-cadence.mjs) separately instrumented WebGPU submissions and the first WebGL 2 draw on Chromium software rendering. It sent synthetic touch after two animation ticks at 60 and 120 Hz. [Eight catches](submissions.json) previously missed the first tick and submitted stale styles on the next two. All 24 ticks now submitted current styles. A value of 1 represents one tick with an up-to-date submission. Software rendering and a virtual clock cannot establish physical display latency or touch feel.

The paired regression tests kept all 17,280 picker frames and 24 switch traces identical for ordinary holds, reversals, cancellation and release, including reduced motion. Native form reset by mouse, keyboard and touch, prevented resets and form handoff passed on all three engines.

## Repeat

Install the site dependencies and Playwright browsers. Run from the repository root.

```sh
previous=$(mktemp -d)
git archive a2bd12358 ports/web | tar -x -C "$previous"
node site/scripts/test-selection-cadence.mjs "$previous/ports/web" --before
node site/scripts/test-selection-cadence.mjs
node site/scripts/test-control-cadence.mjs
node site/scripts/test-picker-motion-work.mjs ports/web "$previous/ports/web"
node site/scripts/test-thumb-lift.mjs ports/web "$previous/ports/web"
node site/scripts/test-control-rebinding.mjs
node site/scripts/test-selection-handoff.mjs
```

The scheduler test also accepts a directory of extracted Web modules. The queue comparison used the same package sources from `a2bd12358` on both runs, replacing only `selection-motion.mjs` and `switch.mjs` in the second run. The baseline recorded the handoff trace before enforcing the new submission assertion.
