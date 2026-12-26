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
