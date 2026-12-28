# Native number calculations during a hold

The [Web stepper](../../../../ports/web/stepper.mjs) asks a detached number field for the next lower and higher values. The buttons, input and change handlers, and repeat timer now reuse those two results while the value, limits, step and default value stay the same. The control still checks the live field and both buttons for availability on every refresh.

## Repeat and reversal

The [replay](../../../../site/scripts/test-stepper-work.mjs) ran on macOS 27.3.1 (26C91), Apple M2 Max on December 29, 2026. Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 used a 390 × 844 viewport at 2×, each in both writing directions. A synthetic finger held the plus button for 28 increments of 0.125, slid to minus for 20 decrements and released at 1. Each trial recorded 48 edits in 5,496 ms on a virtual clock.

| Calls to the browser's stepUp and stepDown methods across six trials | Before | After |
| --- | ---: | ---: |
| Mounting each control | 12 | 12 |
| Press, repeat, reverse and release | 2,334 | 576 |
| Forty further refreshes per control with unchanged inputs | 480 | 0 |

During the hold, the number of calculations fell by 75.3%. Each edit still generated one input and one change. The [paired runs](trials.jsonl) matched every value and event time. Calls are counted on the detached field. The counts exclude the separate tests of changing limits and keyboard activation. Elapsed CPU time, energy and physical input latency remain unmeasured.

## Changes to the field

The replay compared each direction against a fresh native number field after changing the maximum, step, minimum, default value and read-only state. It also covered `step="any"` and an empty value. All 120 button results and availability states matched the previous build. The enabled buttons also matched each browser's native arithmetic. With an empty field, a step of 0.25 and a default of 0.2, WebKit decremented to 0.2 while Chromium and Firefox decremented to −0.05. Glassloom retained that browser difference.

The [clock checks](../../../../site/scripts/test-stepper-clock.mjs) also exercised queued events, coalesced exits and interruption. A fresh run of the [appearance and input test](../../../../site/scripts/test-stepper-parity.mjs) matched all 24 [archived images](../web/) and six 15-state traces byte for byte. Those checks include light and dark appearances, keyboard focus, mouse input and simulated touch. The [SwiftUI reference](../mobile/README.md) remains the earlier iOS and iPadOS 27.3 simulator comparison.

## Reproduce

Use the [browser dependencies](../../../../docs/agent-inspection.md#first-replay). Running without arguments tests the checkout. The paired measurements used `glassloom-9b209e3038e8a89b` and the previous `glassloom-427124e7d7dad0df`.

```sh
node site/scripts/test-stepper-work.mjs "$current"/glassloom-* "$previous"/glassloom-*
node site/scripts/test-stepper-parity.mjs "$output" "$current"/glassloom-*
```
