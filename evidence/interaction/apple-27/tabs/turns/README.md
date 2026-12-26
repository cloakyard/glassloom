# Changing direction during a tab press

XCTest drove the SwiftUI tab bar on iPhone 17 and iPad (A16) simulators, iOS and iPadOS 27.3 (24C64), with normal motion, transparency and contrast. The fixture uses Map, Destinations and Pins. The phone has three equal buttons. The iPad has two outer labels about 66 pt wide and a center label 130 pt wide. A press starts a switch. Six gestures reverse that switch before it settles and two continue past the middle label.

With [the updated dock](../../../../../ports/web/editor-dock.mjs), finger speed and lens speed both limit the tracking lag. The contribution from finger speed builds over one spring time constant so that an instantaneous burst cannot strand the lens. A stationary finger now gets the width of its tab. The default resize period grows with the distance the rim needs to travel, up to twice its base period. The same rules apply at both sizes.

## Measurements

We replayed identical touch packets on WebKit 27.2 on macOS 27.3.1. The baseline is the Web package at `1dbe513f`, the revision at `881caea4`. The light recordings informed tuning. We first inspected dark results after choosing the shape rule, then added the guard for same-frame moves. The pooled results are calibration measurements.

| Matched horizontal observations | Used / requested | Center error in pt, prior → new | Width error in pt, prior → new |
| --- | ---: | ---: | ---: |
| [iPad full sweeps](iPad-sweeps.json) | 504 / 839 | 3.84 → 3.34 | 17.26 → 5.54 |
| [iPhone full sweeps](iPhone-sweeps.json) | 543 / 777 | 2.02 → 1.78 | 1.90 → 1.90 |
| [iPad reversals](iPad-turns.json) | 183 / 212 | 10.47 → 4.75 | 7.04 → 6.84 |
| [iPhone reversals](iPhone-turns.json) | 184 / 196 | 11.38 → 6.18 | 6.31 → 6.31 |
| iPad continuations | 39 / 43 | 10.04 → 10.03 | 19.40 → 7.28 |
| iPhone continuations | 37 / 41 | 5.02 → 5.02 | 2.06 → 2.06 |
| iPad after lift | 82 / 144 | 2.70 → 2.75 | 13.89 → 8.69 |
| iPhone after lift | 104 / 144 | 3.14 → 3.38 | 12.27 → 12.27 |

All errors are means of absolute differences over matched samples. The motion reader takes the first movie frame matching exactly one delivered position within one device pixel. It skips ambiguous edges and repeated coordinates. Press and release have their own display markers. The first 100 ms of press were unchanged on 138 of 144 requested clock positions, with center errors of 16.06 pt on iPad and 5.92 pt on iPhone. Only 186 of the first 288 release positions could be compared. Two light iPad paths had no release pair. The largest rise in release center error was for the return from Map to Destinations after starting on Pins. On ordinary dark phone sweeps, center error increased from 1.66 to 1.70 pt. These bounds do not establish optical identity, presentation latency or physical touch behavior.

Each of Chromium 161, Firefox 162 and WebKit 27.2 matched 148 final selections and 112 change callbacks. No change preceded lift. The [replay](../../../../../site/scripts/replay-tab-input.mjs) also matched all 464 gestures from eight earlier two-appearance Map, Routes and Saved recordings on WebKit. The browser input is synthetic.

## Repeat the comparison

Run `scripts/compare-touch --tab-turns iPhone` and `scripts/compare-touch --tab-turns iPad`. For each recording, use the same replay script with each Web build and retain separate JSON files. Set `device` to iPhone or iPad. The image crops stay outside the repository.

```sh
node site/scripts/replay-tab-input.mjs "$recording" webkit "$trace" --drag
python3 scripts/measure-tab-drag.py "$recording" "$before" "$after" --json "$reports/$device-sweeps.json"
python3 scripts/measure-tab-drag.py "$recording" "$before" "$after" --turns \
  --json "$reports/$device-turns.json" --crops "$frames/$device"
```

Recompute the stored means with `python3 scripts/review-tab-turns.py evidence/interaction/apple-27/tabs/turns`. For a fresh pair of recordings, run `python3 scripts/review-tab-turns.py "$reports" --crops "$frames" --output target/turns.html` to scrub the original SwiftUI crops with the three sets of horizontal bounds. The viewer skips missing measurements.
