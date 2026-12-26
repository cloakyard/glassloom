# Glass button press, drag and lift

XCTest pressed three SwiftUI `.glass` buttons on the same uniform field, held for 0.5 seconds, dragged, paused for 0.45 seconds and lifted. Both iPhone 17 and iPad A16 used the 27.3 simulator (24C64). The horizontal drags ran right in light appearance and left in dark appearance. Each size also had an inside drag, an upward excursion and a diagonal excursion.

All 48 phone drags fired once. The tablet fired 18 times. For each width it accepted the inside drag and the two horizontal lifts 6 and 18 pt past the accessibility frame. It declined the horizontal lifts 32, 44 and 56 pt outside and both other excursions. **The face stayed enlarged even on the declined actions.** The 60 px feedback margin in Glassloom covers the observed horizontal range. The exact turn-off distance, switching sides in one gesture, scroll handoff and physical devices remain open. The Web control leaves activation to the browser.

## Optical comparison

The longer face dimension grew by about 16 pt across sizes. The width of each unscaled reference supplied the resting width of the Web button. Each sample below measures absolute width error in points. The replay reads the scaled span from the DOM at the recorded phase clocks and after the two holds. It checks the stationary button box separately. No finger coordinates are interpolated. Two drags exceeded the existing 100 ms alignment limit and retain only their input and action counts. The other 94 are calibration data.

| Moment | Samples | Before | Revised |
| --- | ---: | ---: | ---: |
| Press | 2,210 | 7.728 | 1.508 |
| Held | 94 | 7.529 | 0.837 |
| End of drag | 94 | 15.034 | 0.710 |
| Release | 2,200 | 3.844 | 1.279 |

WebKit 27.2 and Chromium 161 produced the table above. Firefox 162 differed by at most 0.004 pt. The baseline used the 1.13 scale, immediate exit and original spring in `f19cec89`. Actual screen timing, browser click synthesis, moving pointer feedback between endpoints, ink and shading are outside this metric.

## Reproduce

Run `scripts/compare-touch --buttons iPhone` and repeat with `iPad`. Pass each run’s light and dark folders to `python3 scripts/measure-button-press.py` and save the JSON streams as `phone-light.json`, `phone-dark.json`, `tablet-light.json` and `tablet-dark.json` in a separate folder. The reader measures both edges on the horizontal centerline and records each usable magenta timestamp once. The video can omit a stamp. Run `node site/scripts/replay-button-input.mjs` to grade this archive or append the new folder to grade another run.

## Single, double and triple taps

Two sets of four recordings used the same buttons and appearances. Every tap incremented the SwiftUI action count exactly once by lift, 144 of 144. The gap between dispatch of one lift and the next down within each burst was 1.13–2.02 ms. None of the 72 interrupted releases lasted long enough for a 16 ms reading. The cyan marker identifies the contact even if its first frame is missing. The magenta marker indexes the press or release clock within that contact.

Width grew by more than 1 pt above rest in **1 of 24 singles, 4 of 24 doubles and 23 of 24 triples**. The threshold separates visible growth from edge noise in these movies. It does not establish a duration threshold for real touch. The current Web spring exceeded 1 pt in all 72 sequences. This explains why the held-button results alone overstate agreement on brief contacts.

The table shows mean absolute width error in points for WebKit 27.2 at the native stamps. Chromium 161 matched to the displayed precision. Firefox 162 differed by up to 0.003 pt. The two sets use the same Web build, `glassloom-b50190cdc138a6a6`.

| Capture | First press | Subsequent presses | Final release |
| --- | ---: | ---: | ---: |
| [Initial](retaps/initial) | 2.200 (125) | 7.344 (79) | 2.768 (791) |
| [Repeat](retaps) | 2.034 (121) | 6.448 (82) | 2.837 (785) |

We also tried delaying growth by 85 ms from rest, with a 170 ms spring, 0.10 bounce and no minimum pulse. This reduced mean error on the initial recordings but missed 12 of 14 sequences with visible growth in each set. The default keeps immediate feedback. A separate synthetic cancellation test catches the returning button 210 ms after lift and cancels 1 ms later. It checks continuity through the remaining compression. Re-gripping that late on a physical device remains open.

Run `scripts/compare-touch --retaps iPhone` and repeat with `iPad`. Pass each light and dark folder to `python3 scripts/measure-button-press.py --retaps` and save the four outputs using the same filenames as the drag study. Each group contains one to three taps. Down and up are milliseconds from the first delivered press. Width readings are relative to the corresponding press or lift. Each action count is cumulative within its appearance. To replay the archived sets, run from the repository root.

```sh
node site/scripts/replay-button-input.mjs --retaps evidence/interaction/apple-27/buttons/retaps/initial
node site/scripts/replay-button-input.mjs --retaps
```
