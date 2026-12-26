# Pressure during a fast tab switch

The [Web dock](../../../../../ports/web/editor-dock.mjs) now lets the rim lag farther behind the grip when the switch spring is faster than the pressure spring. The extra term uses the fraction of spring energy above the pressure response, the progress of the grip and its squared speed. It falls to zero as the grip stops. The center and width use the same fraction of travel. The rule depends on the two configured durations. It applies to either layout with no device-specific correction.

The [test](../../../../../site/scripts/test-editor-consumer.mjs) assigns the same fast switch to both layouts and mirrors each in right-to-left text. A single 60 ms step must match six 10 ms steps. The grip keeps its travel and selection stays on the initial tab until lift.

## Measurements

The earlier iPhone and iPad recordings informed the choice of response. After the change at `fbd71d8e`, we recorded a separate light and dark run on the iPad (A16) simulator at 2× with iPadOS 27.3 (24C64). The iPhone 17 results reuse the [previous recordings](../landing/README.md) at 3× with iOS 27.3 (24C64). All used XCTest touch at standard motion, transparency and contrast. WebKit 27.2 on macOS 27.3.1 replayed the delivered packets on `glassloom-f40039a51df5a9ef` and `glassloom-eac2c5c59403f4aa`.

Mean absolute error in horizontal points is measured on matched observations. The turn group includes six reversals and two continuations per appearance. A press covers up to 100 ms before the first move. Release covers the first nine requested samples after lift.

| Recording and phase | Matched / requested | Center, prior → revised | Width, prior → revised |
| --- | ---: | ---: | ---: |
| [iPad turns](iPad-turns.json), press | 70 / 71 | 12.786 → 10.878 | 6.700 → 5.688 |
| iPad turns, drag | 225 / 257 | 6.405 → 6.185 | 7.408 → 7.352 |
| iPad turns, release | 127 / 144 | 2.857 → 2.864 | 4.353 → 4.356 |
| [iPad held switches](iPad-landings.json), press | 38 / 40 | 10.929 → 8.392 | 7.089 → 6.092 |
| iPad full sweeps, drag | 773 / 816 | 3.178 → 3.178 | 5.707 → 5.707 |
| [iPhone turns](iPhone-turns.json), press | 57 / 68 | 4.531 → 4.531 | 1.954 → 1.954 |
| [iPhone held switches](iPhone-landings.json), press | 31 / 37 | 6.153 → 6.153 | 2.013 → 2.013 |

On the fresh iPad turns the mean signed lead in the direction of travel fell from 3.689 to 0.045 pt. Individual errors still varied widely. In the first 50 ms, center error fell from 12.782 to 12.353 pt across 30 pairs. From 50 through 100 ms it fell from 12.789 to 9.773 pt across 40 pairs. Fifteen of 16 path and appearance combinations improved. The dark return to the middle after touching the last tab got 0.445 pt worse across five observations. The mean errors on release rose by less than 0.01 pt.

All iPhone means stayed unchanged with the default slower switch. The prior release comparison included a different build with a shorter visible return. Counts can change because each comparison requires visible lenses in both builds. Chromium 161, Firefox 162 and WebKit 27.2 each matched 148 selections and 112 change callbacks across the two devices, without an early change.

## Reproduction and limits

Follow the [native capture and replay instructions](../../../../../docs/integration.md#compare-tab-motion-on-mac). Use `--turns` for the paired frame reports and `--landings` for the held switches and ordinary sweeps. Use `--held-out` only for independent captures. Recompute the saved turn measurements with the command below.

```sh
python3 scripts/review-tab-turns.py evidence/interaction/apple-27/tabs/pressure
```

The 799 matched frames in the offline viewer use native SwiftUI crops and Web geometry at the corresponding events. A marker must be readable and a moving contact must identify one delivered position. Timing under load, optical distortion, vertical shape and physical touchscreen behavior remain unverified.
