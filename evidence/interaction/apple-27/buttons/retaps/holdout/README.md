# Independent rapid button presses

Xcode 27.3 (27C47) ran the SwiftUI fixture on fresh iPhone 17 and iPad A16 simulators on December 28, 2026. Both used 27.3 (24C64), portrait, default contrast, motion and transparency. XCTest sent one, two and three taps to each of three label widths. All 72 taps produced exactly one action each. Read the native measurements for [iPhone Light](phone-light.json), [iPhone Dark](phone-dark.json), [iPad Light](tablet-light.json) and [iPad Dark](tablet-dark.json).

## Why the response stayed the same

A candidate shortened the re-grip response time from 12.5 to 10 ms and amplified the residual grip by the cube of incoming upward speed divided by 1.5, added to one. The speed ratio was capped at two and the total grip at one. The candidate reduced third-press mean width error on the prior repeat from 4.925 to 4.494 pt. We fixed the candidate before these four new recordings. On the fresh sample it increased third-press error from 3.122 to 3.217 pt and combined error from 0.652 to 0.656 pt. Both models matched visible growth in 32 of 36 sequences. These are analytical results before browser rounding. We kept the original response.

## Browser and Rust replay

The [browser replay](web.txt) drove the packaged control at all 1,074 stamped readings per engine. Chromium, Firefox and WebKit reproduced the same widths and tint when the events were queued until the next sampled frame. Mean absolute width error was 0.65 pt overall and 3.12 pt during the third press. One single and two double sequences missed growth above 1 pt. One triple sequence grew on Web alone. Peak outliers, physical touches, intermediate positions between movie stamps and device presentation times remain open.

The [Rust CPU change](../../../../../performance/button-lift/README.md) preserves the response. Across the eight archived and fresh input sets, Rust and Web differed by less than 0.000001 pt in 11,179 direct comparisons. Agreement between implementations does not establish a match to SwiftUI.

## Reproduce

Run the two captures sequentially using the [existing protocol](../validation/README.md#repeat). Use the resulting folders as phone and tablet in the measurement commands there. To replay the checked-in observations from the repository root, run

```sh
node site/scripts/replay-button-input.mjs --retaps evidence/interaction/apple-27/buttons/retaps/holdout
scripts/check-springs
```
