# Three rapid touches on iPhone and iPad

On December 29, 2026 we measured SwiftUI glass buttons on fresh iPhone 17 and iPad (A16) simulators running 27.3 (24C64) in portrait. Xcode 27.3 (27C47) ran on an M2 Max. Each device used light and dark appearance with standard motion, transparency and contrast. [Repeat the capture and extraction](../validation/README.md#repeat) one simulator at a time.

Across Go, Soundings and Save selected locations, XCTest delivered 72 contacts in 36 bursts and SwiftUI reported 72 actions. The [light](phone-light.json) and [dark](phone-dark.json) phone captures contain 514 stamped widths. The [light](tablet-light.json) and [dark](tablet-dark.json) tablet captures contain 515. The labels, resting widths and contact delivery times come from the fixture. This study measures simulated input and visible button width. Physical presentation timing and other button sizes remain open.

## Results

The [spring check](../../../../../../scripts/check-button-load.mjs) samples the shared response at the recorded times. The long settling period accounts for 80% of the data. We now also grade the third press separately, where timing errors are most visible.

| Phase | Stamps | Mean absolute width error in pt | 95th percentile in pt |
| --- | ---: | ---: | ---: |
| First press | 120 | 0.131 | 0.338 |
| Second press | 48 | 1.169 | 2.780 |
| Third press | 37 | 3.090 | 11.950 |
| Settling | 824 | 0.443 | 2.308 |
| All | 1,029 | 0.536 | 2.589 |

The [packaged Web replay](web.txt) matched all 36 classifications in each browser. Only the 12 triples grew by more than 1 pt. Queuing events between animation ticks reproduced the ordinary replay at every stamp in Chromium, Firefox and WebKit. The replay checks geometry independently of action dispatch.

```sh
scripts/check-springs
node site/scripts/replay-button-input.mjs --retaps evidence/interaction/apple-27/buttons/retaps/december-29
```

## Why the pressure curve stayed unchanged

We froze an experimental grip fraction before scoring these four new captures. With position `x` and velocity `v` at the turn, it used `h = max(0, x - 0.018 * abs(v))` and `min(1, sqrt(h * (1 + 0.5 * max(0, v)^2) / (0.1 + 5 * h)))`. Rise and release times stayed fixed.

On 177 older third-press samples the mean fell from 3.248 to 3.058 pt and p95 from 12.271 to 10.907 pt. On the fresh data the [mean fell to 2.853 pt but p95 rose to 12.599 pt](comparison.json). In a separate sensitivity check, 113 of 2,052 simulated pairs shifted by over 4 pt. A 100 ms press, 1.5 ms gap and 65 ms press shifted the width 10.54 pt at 55 ms into the second press. These synthetic pairs measure sensitivity only. More reference observations around rapid handoffs are needed before changing the response.
