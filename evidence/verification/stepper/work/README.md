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

## iPhone and iPad simulator input

On December 29, Xcode 27.3 ran the [same sequence](../../../../reference/search-web/StepperTests.swift) in a WKWebView on iOS and iPadOS 27.3 (24C64). Each portrait simulator used the same stylesheet for both builds. XCTest tapped plus and minus, held plus until the upper limit, crossed to minus without lifting, held until the lower limit, then lifted and tapped plus again. The test waited for the page to report each release before starting another gesture.

| Trace | Native calls before | Native calls after | First repeat after contact, before → after |
| --- | ---: | ---: | ---: |
| [iPhone 17](mobile/iPhone-17.json) | 89 | 18 | 503 → 504 ms |
| [iPad A16](mobile/iPad-A16.json) | 91 | 18 | 504 → 504 ms |

Both builds made two additional calls at setup. The original count during the hold differed by two between devices. Across the two sequences, calls after setup fell from 180 to 36. Each edit still emitted one input and one change, with values 0.625, 0.5, 0.625, 0.75, 0.625, 0.5, 0.375, 0.25 and 0.375. Both targets measured 47 × 44 CSS pixels. Each of the four releases cleared pressure within the 100 ms observation interval. At the lower limit the minus button reported itself disabled.

The [page](../../../../reference/search-web/Stepper.html) recorded trusted WebKit touch events and the time of each input. The delay above runs from pointer down to the first repeat input, before presentation. This comparison covers simulated input in WKWebView. The [SwiftUI measurements](../mobile/README.md) cover the native control separately. Physical latency, Safari browser chrome and pen input remain unmeasured.

In all three desktop engines the updated package also rejected all eight capitalizations of `step="any"` at mount without changing the buttons. An existing control switched to that value disabled both buttons, then accepted an increment immediately after restoring a numeric step.

## Touch after the keyboard recovery fix

The [Chromium keyboard fix](../../control-updates/README.md#space-after-a-stepper-touch) changes how the stepper handles a finger lifting. We repeated this comparison with `glassloom-e4cfb250c942756c` and the original `glassloom-427124e7d7dad0df` baseline on [iPhone 17](retry/iPhone-17.json) and [iPad A16](retry/iPad-A16.json) simulators running 27.3 (24C64). On both, the two taps, held reversal and fresh tap produced the same nine edits in order, with no extra step on lift. Each revised run used 18 native calculations. Both baseline runs used 89. These counts exclude two setup calls per control.

## Reproduce

Use the [browser dependencies](../../../../docs/agent-inspection.md#first-replay). Running without arguments tests the checkout. The paired measurements used `glassloom-4b52b9662cfeab0b` and the previous `glassloom-427124e7d7dad0df`.

```sh
node site/scripts/test-stepper-work.mjs "$current"/glassloom-* "$previous"/glassloom-*
node site/scripts/test-stepper-parity.mjs "$output" "$current"/glassloom-*
```

Build the two preview directories with `node ports/web/build.mjs "$output"` in separate checkouts of `b1a0616ad` and `bd692d677`. Set `previous` and `current` to their absolute output directories. Regrading requires only Python. For another simulator capture, use the same Xcode runtime and XcodeGen on a Mac with both VMs stopped. The script deletes each disposable simulator before creating the next.

```sh
python3 scripts/check-webkit-stepper --check-recorded
python3 -m unittest scripts.test_webkit_stepper
scripts/check-webkit-stepper --capture "$previous" "$current" target/stepper-touch
```
