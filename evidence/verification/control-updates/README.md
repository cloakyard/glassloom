# Controls during a host update

A player can receive a new duration while a finger holds its playback slider. The thumb must follow the input's current value. If the range changes and returns to its old limits during the same press, the release must leave the new state alone. A render that repeats the same attributes should keep the press alive.

## Behavior and work during a drag

On December 28, 2026, the [browser replay](../../../site/scripts/test-control-rebinding.mjs) mounted a media slider, switch and stepper in Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 on macOS 27.3.1 (26C91). Each ran at 390 × 844 CSS px, 2×, with reduced motion in light left-to-right and dark right-to-left layouts. We compared [the previous package](before.json) (`glassloom-69954b62a612c035`) with [the new package](after.json) (`glassloom-d5b72579c77f4d37`).

| Observation | Before | After |
| --- | ---: | ---: |
| Thumb within 0.1 CSS px of the browser's value after a limit, step or default update | 22/48 | 48/48 |
| Switch track agrees with the checkbox after changing the default | 12/24 | 24/24 |
| Slider cancels a stale release after a temporary limit or step change | 0/36 | 36/36 |
| Stepper taps survive a repeated attribute or label update | 6/36 | 36/36 |
| Temporary stepper limit changes block the stale release | 12/12 | 12/12 |
| Layout reads during 192 redundant writes to the slider maximum | 192 | 0 |

The layout counter wraps only the range input's `getBoundingClientRect()` during 32 identical writes per run, each followed by a microtask. It excludes movement, lift and frame callbacks. The result measures avoided reads. Frame rate, latency and battery use require separate tests.

Synthetic touch probes deliver the lift before and after the observer runs. Browser-routed mouse drags in all three engines and emulated touch in Chromium committed once, cancelled once and committed again on a new press. Space on the stepper produced one, zero and one change in the corresponding trials. Loading the initial slider defaults produced no edit callbacks.

## Keyboard focus after Escape

On December 29, 2026, we held a media slider, switch or stepper that already had keyboard focus. [The previous build](escape/before.json) (`glassloom-e9ee5b5b4b9ae1d3`) kept the ring visible during 16 mouse grips. In the other 92 cases the ring stayed hidden after Escape. [The updated build](escape/after.json) (`glassloom-76dd8afc86cbb58e`) hid the ring during all 108 grips and restored it on Escape before release. The control kept native focus throughout. The surrounding form received no Escape.

The [replay](../../../site/scripts/test-control-rebinding.mjs) records the computed 2 px outline during the grip and after Escape as two booleans. Each file contains the `rings` results by browser and direction. The slider (`field`) rolled back to 50, the switch (`toggle`) stayed off and the stepper (`plus`) kept only the initial mouse increment. Late releases changed nothing. Arrow Up or Space then made one edit. Remounting a plain touch slider on the same range cleared the media slider’s focus treatment. Remounting the media slider restored it.

The browser versions, macOS build, viewport and appearances match the host update replay above. Each ran with both standard and reduced motion. Playwright routed 36 mouse sequences and all keyboard events. Chromium routed 12 emulated touch sequences. The other 24 touch sequences and all 36 pen sequences used synthetic pointer events. These are browser style and behavior checks. Physical touch, pen and paired SwiftUI recordings for this sequence remain open.

The [standalone consumer](../../web/consumer.json) passed all three browsers. Two preview ZIPs matched SHA-256 `7c912f759b87322e2b3990a8eebfecb46617707d38610f76732f55bc015f2103`. All 84 file hashes verified. The extracted package reproduced the source replay exactly.

## Space after a stepper touch

In Chromium 161.0.8219.4 on macOS 27.3.1, a cancelled touch on an already focused increment button could lose the next keyboard step. Both Space events reached the button, yet releasing the key produced no browser click. CPU throttling reproduced the failure with the key held for 180 ms. The pointer session now claims the owning finger’s release through the shared touch handler. Native scrolling and keyboard activation remain under browser control.

The [packaged replay](stepper-touch.json) used Glassloom `glassloom-e4cfb250c942756c`. Chromium received touch input through its automation protocol and keyboard input from Playwright. In both layout directions, cancelling with Escape and holding Space changed 5 to 6 once. A tap followed by Space changed 5 to 6 to 7. Each Space produced exactly one trusted keyboard click. A disabled target left the touch unconsumed. A vertical swipe scrolled 65 CSS px, delivered one pointer cancellation and left the value at 5. Neither path left the control pressed.

The [test](../../../site/scripts/test-control-rebinding.mjs) also replays focus and input handoff in Firefox and WebKit. The directed 180 ms touch-to-keyboard check uses Chromium. Physical keyboard and touch combinations are unverified.

## SwiftUI reference and settled endpoints

On the [iPhone 17](iPhone/interactions.json) and [iPad A16](iPad/interactions.json) simulators, XCTest ran five tests in both appearances on iOS and iPadOS 27.3 (24C64). All 20 passed with matching conditions. The [phone](iPhone/screenshots.json) and [tablet](iPad/screenshots.json) captures include the stepped slider at both limits, the stepper at its upper bound, two shape profiles and local image decoding success and failure. Row actions have assertions in the reports.

The [image check](../../../scripts/check-catalog-slider.py) sampled all eight SwiftUI endpoint captures at their original scale. The [browser run](web.json) checked 24 settled states, including the return to zero, on a 280 px rail. The centers sit 18.5 px in from each end and the filled and empty center colors match the SwiftUI samples. Right-to-left Web mirrors the left-to-right reference. See the [upper limit](<iPhone/light/testBoundedSlider Upper limit.png>) and [lower limit](<iPad/dark/testBoundedSlider Lower limit.png>).

The simulators ran SwiftUI. The host mutations above exercise Glassloom's own controller contract. Physical touch, display timing and SwiftUI behavior during a range replacement remain open.

## Repeat

Run from the repository root after setting up the [browser](../../../docs/agent-inspection.md#first-replay) and [simulator catalog](../../../reference/catalog/README.md).

```sh
node site/scripts/test-control-rebinding.mjs
node site/scripts/test-slider-endpoints.mjs
python3 scripts/check-catalog-slider.py --control-updates evidence/verification/control-updates
node site/scripts/check-apple-gpu.mjs evidence/verification/control-updates/package --validation-only
for device in iPhone iPad; do
  scripts/compare-catalog "$device" --interactions --screenshots \
    --test testValues --test testBoundedSlider --test testShapeProfiles \
    --test testLocalImage --test testRowActions
done
```

To replay an extracted package, pass its versioned module directory to `test-control-rebinding.mjs`. Add `--baseline` after the directory to collect a failing historical comparison.

At the December 28 checkpoint, two independent preview ZIP builds matched SHA-256 `690b31052a5cd5e7a950af6f26212c7df4bc10d226c5f835e566b4c2a7c1c76f` and all 84 manifest entries verified. The extracted module reproduced the source results. [Chromium](package/chromium-validation.json) and [WebKit](package/webkit-validation.json) each passed 1,000 recovery checks across WebGPU and WebGL 2 on the M2 Max. These tests cover recovery on macOS.
