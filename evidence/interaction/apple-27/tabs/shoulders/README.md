# Tab release across unequal labels

When a lens grows, the leading edge moves by half the rate of change in width even if the center stays still. The Web dock now accounts for that motion when transferring a drag to the landing spring. A widening lens spends less speed moving its center. A narrowing lens can catch up. If the selection reaches the outside of the bar, only the raised rim carries the remaining displacement. That displacement is limited to the extra horizontal padding and vanishes as the two springs settle.

## Recorded contacts

Xcode 27.3 drove SwiftUI in portrait on iPad (A16) at 2× and iPhone 17 at 3×, with iPadOS and iOS 27.3 (24C64), light and dark, standard motion, contrast and transparency. The [four new recordings](captures.json) cover 148 gestures and 32 turn binding checks. Of 288 requested early release stamps for turns, 284 were visible. Scoring also requires an identifiable rim and both Web measurements.

We used the [previous study](../release/README.md) to choose the response. WebKit 27.2 on macOS 27.3.1 replayed the new recordings against `682c3e14` and `debcde69`. These are mean absolute horizontal errors against SwiftUI in points. Each pair uses the same simulator frame. The width columns agreed across builds. The delayed test holds the Web press and lift handlers up to 80 ms. Its denominator counts eligible on-time pairs.

| Release | Pairs | Center before → after | Width |
| --- | ---: | ---: | ---: |
| [iPad turns and continuations](iPad-turns.json) | 126 / 144 | 2.322 → 1.779 | 3.546 |
| iPad delayed turns | 67 / 126 | 2.448 → 1.545 | 2.495 |
| [iPad sweeps](iPad-landings.json) | 153 / 180 | 2.946 → 2.457 | 3.814 |
| iPad holds | 51 / 72 | 0.461 → 0.461 | 7.150 |
| [iPhone turns and continuations](iPhone-turns.json) | 115 / 144 | 2.066 → 2.066 | 5.248 |
| iPhone delayed turns | 62 / 115 | 1.250 → 1.250 | 3.046 |
| [iPhone sweeps](iPhone-landings.json) | 154 / 180 | 2.396 → 2.396 | 3.638 |
| iPhone holds | 63 / 72 | 0.361 → 0.361 | 1.365 |

Seven of eight iPad turn paths improved across appearances. Map → Pins → Destinations, which previously regressed, improved from 1.548 to 1.315 pt. Destinations → Pins → Map worsened from 2.069 to 2.679 pt. Equal-width iPhone tabs, press and drag means stayed unchanged.

## Reading the rim as it fades

The optional continuity check uses native positions only. A release observation must fall beyond the two preceding accepted positions in the same direction to be excluded. The allowance for each is the narrowest tab width plus 1,040 pt/s times the actual gap. This allows a full slot of movement plus twice the fastest commanded sweep speed. Excluding a frame leaves both Web models out of that comparison. Raw observations, scores and the two checks for each rejected frame remain in the JSON.

We checked the rule on two prior studies before scoring this one. Of 1,342 matched release pairs, the check flagged four incorrect iPad fits. Recomputing those studies left all original fields unchanged.

In the new iPad light movie, frames 3462 and 3463 put the rim at x = 374 during a sweep and 5514 put it at x = 385 during a held switch. All three images show the selection around Pins near x = 508. The check excluded these three. With them included, iPad sweep center error was 4.637 → 4.154 pt across 155 pairs. The held mean was 2.819 pt on both builds across 52 pairs. No turn or iPhone samples were excluded.

**A smaller incorrect fit remains in the table.** In light fast-forward frame 4917 the center estimate moves from 510 to 436.75 and back to 509.5 pt. The image still shows Pins. The player warns about a jump larger than a slot, even if the timing allowance keeps it. Omitting that frame as a sensitivity check gives 2.502 → 2.006 pt over 152 sweep pairs. The fast-forward path itself still worsens from 1.935 to 2.767 pt on its other 12 pairs.

## Interruption and bounds

Chromium 161, Firefox 162 and WebKit 27.2 each matched 148 selections and 112 change callbacks in each delivery mode. The [controlled tab cases](../../../../../site/scripts/test-tab-clock.mjs) improved from 40 to 48 of 48 per engine. The new cases reverse both the physical direction and width change, then catch the lens 80 ms after release. All 37 shared contact cases continued to pass. All [108 edge checks](edges.json) stayed within bounds, including a 158 pt marker shrinking to 52 pt.

Use the [recording and player instructions](../../../../../docs/integration.md#compare-tab-motion-on-mac) to repeat the comparison. Recheck the stored measurements with both commands below. The player shows the original frames and lets you switch between the two sets of scores.

```sh
python3 scripts/review-tab-turns.py evidence/interaction/apple-27/tabs/shoulders
python3 scripts/review-tab-turns.py evidence/interaction/apple-27/tabs/shoulders --landings
```

These are Web bounds on a controlled clock and simulator pixel estimates. Physical touch, frame presentation latency, vertical deformation and optical refraction remain unverified here.
