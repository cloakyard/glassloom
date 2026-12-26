# Tab motion from press to lift

The [Web dock](../../../../../ports/web/editor-dock.mjs) carries the motion left at lift into one last widening of the rim. A fast flick approaching either end leaves less room for forward motion, so more of that motion goes into the width. Waiting before lift lets the pulse fade. During a switch both edges now follow the same fraction of the grip’s progress. The underlying tab layout, selection on lift and travel of the grip stay unchanged.

We used the [earlier recordings](../turns/README.md) for tuning. The measurements below use four fresh XCTest runs on iPhone 17 at 3× and iPad (A16) at 2×, in light and dark on iOS and iPadOS 27.3 (24C64). Motion, transparency and contrast were at standard settings. Both Web builds replayed the same delivered inputs on WebKit 27.2 on macOS 27.3.1. We chose the revision before scoring those recordings. The comparison is from `glassloom-2c428c2279678393` to `glassloom-f40039a51df5a9ef` at `2f11b278`.

## Horizontal rim measurements

Each cell reports mean absolute error in points. The turn group includes the six reversals and two continuations in each appearance. Press covers the first 100 ms. Release covers the first nine requested measurements after lift.

| Device and phase | Used / requested | Center, prior → new | Width, prior → new |
| --- | ---: | ---: | ---: |
| [iPhone turns](iPhone-turns.json), press | 57 / 68 | 5.875 → 4.531 | 1.954 → 1.954 |
| iPhone turns, drag | 200 / 227 | 6.483 → 6.462 | 6.943 → 6.943 |
| iPhone turns, release | 106 / 144 | 2.562 → 2.566 | 10.700 → 5.540 |
| [iPad turns](iPad-turns.json), press | 52 / 57 | 13.173 → 12.495 | 6.130 → 5.371 |
| iPad turns, drag | 228 / 261 | 4.736 → 4.727 | 6.724 → 6.586 |
| iPad turns, release | 72 / 144 | 2.170 → 2.169 | 7.864 → 4.216 |
| [iPhone held switches](iPhone-landings.json), release | 36 / 72 | 0.476 → 0.476 | 3.264 → 1.799 |
| iPhone full sweeps, release | 104 / 180 | 3.510 → 3.510 | 5.939 → 3.384 |
| [iPad held switches](iPad-landings.json), release | 34 / 72 | 0.749 → 0.749 | 11.038 → 6.604 |
| iPad full sweeps, release | 101 / 180 | 3.337 → 3.337 | 4.997 → 3.922 |

For the ten ordinary sweeps per appearance the moving center and width scores stayed unchanged on both devices. Of the 32 turn cases, 27 had a paired measurement after release. Width error fell in 24. It rose by 2.77 pt in dark and 2.10 pt in light on the iPhone return from Pins to Destinations, and by 2.14 pt in dark on the iPad return from Map to Destinations. The largest remaining press error is on the iPad. Both appearances show an early lead.

All 148 selections and 112 change callbacks matched the native transitions separately in Chromium 161, Firefox 162 and WebKit 27.2. None changed before lift. The Web input is a synthetic reconstruction of simulator touches.

## Coverage and reproduction

A pair requires a unique native stamp, a readable rim and an active lens in both builds. For a drag the position must identify exactly one delivered packet within a device pixel. The player skips omitted observations. Only 17 of 72 dark iPad release stamps on the eight turn paths yielded pairs. Capture ran alongside other simulator activity. The comparison cannot isolate display timing, physical touch, vertical shape or refraction.

Follow the [tab motion instructions](../../../../../docs/integration.md#compare-tab-motion-on-mac) for fresh recordings. Run `python3 scripts/review-tab-turns.py evidence/interaction/apple-27/tabs/landing` to recompute the turn summaries from the saved pairs. The two landing summaries use `--landings` with the same inputs. The offline viewer includes 715 matching crops for the turn paths.
