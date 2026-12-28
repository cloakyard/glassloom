# Lift during a moving hold

A slider can stretch and a switch can move through the center of its rail while each thumb stays fully raised. The [shared update](../../../ports/web/contact.mjs) now changes `data-lift` only when the optical height changes. The [switch](../../../ports/web/switch.mjs) writes its CSS scale at the same time. The [media slider](../../../ports/web/media-slider.mjs) still stretches past the capped optical height. Both controls request their final clear when the thumb lands.

## Replay

On December 29, 2026, the [test](../../../site/scripts/test-thumb-lift.mjs) ran in Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 on macOS 27.3.1 (26C91), Apple M2 Max. Each browser used a 390 × 844 viewport at 2×. It replayed synthetic touch in both writing directions, with normal and reduced motion, ending in a lift or pointer cancellation.

Each run held the thumb for 650 ms, moved past the far stop, returned to the starting point, moved past the stop again and allowed a second for release. The test sampled every 10 ms on a virtual clock. A mutation observer counted changes to `data-lift`, including repeated assignments. A wrapper counted calls to set or remove `--gl-lift` on the switch thumb.

| Work across all 48 trials | Before | After |
| --- | ---: | ---: |
| Switch lift attribute mutations | 1,464 | 432 |
| Media slider lift attribute mutations | 1,632 | 360 |
| Repeat assignments of the same lift | 2,304 | 0 |
| Switch CSS calls with normal motion | 1,794 | 432 |
| Switch CSS calls with reduced motion | 756 | 0 |

Across both controls, lift mutations fell from 3,096 to 792 (74.4% fewer). Switch CSS calls fell from 2,550 to 432 (83.1% fewer). During the 90 movement samples of each trial, both counts fell to zero. The remaining lift updates occur during press and release.

The [paired trials](trials.jsonl) compare each of 255 samples before and after the change. At every sample the test checked the thumb rectangle, lift, rail style, field value, change event count, surface invalidation count and optical layer enablement. Each trace digest covers these observations. All 24 releases committed once. All 24 cancellations restored the original binding.

These counts measure DOM work on desktop browsers. Physical touch, GPU pixels, real display timing, native comparisons and energy use remain unverified by this replay.

## Reproduce

Install the [browser dependencies](../../../docs/agent-inspection.md#first-replay). The first argument is the current Web module directory. The optional second argument enables frame comparisons against a previous build. The saved trials use `glassloom-427124e7d7dad0df` and `glassloom-b0ac17d2c4b7c706`.

```sh
node site/scripts/test-thumb-lift.mjs "$current"/glassloom-* "$previous"/glassloom-*
```
