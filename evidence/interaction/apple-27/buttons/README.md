# Glass button press, drag and lift

## Continuous touch response

The updated Web button agreed with SwiftUI about visible growth in **64 of 72 rapid sequences**, up from 28. It agreed on 18 of 24 singles, 23 of 24 doubles and 23 of 24 triples. We count a sequence as growing when the face exceeds its own resting width by more than 1 pt at least once at a common sample time. A small change can still be visible in the tint. The width test says nothing about activation.

We chose one curve using the iPhone drag presses and [initial rapid taps](retaps/initial). The face starts growing on contact, approaches full size on a sixth-power curve and retains position and velocity across releases and new presses. From rest it reaches 63% of full growth at 150 ms. Residual enlargement shortens the rise. The 380 ms return with 0.48 bounce stays the same. The touch tint still starts immediately. These are fitted parameters for Glassloom.

The iPad recordings and [repeat taps](retaps) were held out of this fit, though we had studied them for earlier versions. The [six hold lengths](dwell) were recorded after choosing the curve. All used XCTest touch on SwiftUI `.glass` in the iPhone 17 iOS 27.3 and iPad A16 iPadOS 27.3 simulators (24C64), in both appearances with standard motion.

### Width error by device

We compared WebKit 27.2 on `f2eb34dc` (the previous 450 ms spring with a 72 ms minimum) and `d56173b2` (continuous growth without the minimum). Columns show mean absolute error and nearest-rank 95th percentile of absolute error in points. For drags we report the initial press here. For tap and hold sequences we include every stamped press and release sample, so longer phases contribute more readings.

| Input | Device | Samples | Previous MAE → revised | Previous p95 → revised |
| --- | --- | ---: | ---: | ---: |
| Drag press | Phone | 1,086 | 1.534 → 1.022 | 4.853 → 4.105 |
| Drag press | Tablet | 1,124 | 1.483 → 1.196 | 4.561 → 5.532 |
| Initial taps | Phone | 503 | 2.904 → 1.189 | 9.046 → 5.248 |
| Initial taps | Tablet | 492 | 3.220 → 0.656 | 10.462 → 3.158 |
| Repeat taps | Phone | 514 | 2.987 → 1.105 | 9.264 → 5.789 |
| Repeat taps | Tablet | 474 | 3.094 → 1.046 | 9.240 → 4.209 |
| Six holds | Phone | 1,249 | 1.886 → 1.530 | 6.213 → 6.589 |
| Six holds | Tablet | 1,220 | 2.003 → 1.626 | 6.508 → 7.163 |

Across devices the initial rapid set improved from 3.060 to 0.925 pt MAE and 10.148 to 4.274 pt p95. The repeat improved from 3.039 to 1.077 pt MAE and 9.240 to 4.580 pt p95. **Second and third presses still have large errors.** For those stamps alone, initial MAE fell from 7.344 to 3.066 pt but p95 rose from 10.867 to 13.733 pt. Repeat MAE fell from 6.448 to 4.452 pt while p95 rose from 9.264 to 14.186 pt.

For drags the pooled press MAE fell from 1.508 to 1.110 pt and p95 rose from 4.713 to 4.871 pt. Held MAE fell from 0.837 to 0.826 pt. The end of the drag and release stayed at 0.710 and 1.279 pt MAE.

### Independent holds

XCTest pressed “Go”, “Soundings” and “Save selected locations” for six requested durations per button. Every press fired once (72 of 72). The simulator sometimes delivered a longer contact. We grouped by request and replayed the actual down and up times. Each row pools 12 trials across devices, appearances and widths. Errors are in points.

| Requested ms | Delivered ms | Press MAE | Press p95 | Release MAE | Release p95 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 50 | 47.4–85.4 | 2.045 → 0.043 | 4.762 → 0.208 | 2.162 → 0.238 | 6.607 → 0.978 |
| 95 | 102.9–118.9 | 2.376 → 0.827 | 4.795 → 2.825 | 1.512 → 1.281 | 5.070 → 3.965 |
| 155 | 166.1–185.8 | 2.316 → 1.681 | 5.303 → 6.165 | 2.353 → 3.281 | 7.036 → 9.475 |
| 230 | 232.7–255.5 | 2.106 → 1.513 | 5.154 → 6.400 | 2.330 → 2.197 | 8.177 → 7.824 |
| 350 | 355.1–369.7 | 1.615 → 1.329 | 4.641 → 5.449 | 2.918 → 2.855 | 9.367 → 9.148 |
| 500 | 499.5–516.3 | 1.471 → 1.086 | 4.785 → 4.919 | 0.856 → 0.853 | 2.235 → 2.257 |

SwiftUI exceeded 1 pt on none of the 50 ms trials and all 60 longer trials. Agreement rose from 60 to 70 of 72. The two remaining mismatches were extra growth on the shortest trials. Across 2,469 samples MAE fell from 1.944 to 1.577 pt but p95 rose from 6.394 to 6.844 pt. The return after the 155 ms request remains a particular weakness. Simulator scheduling and missing video frames limit conclusions about onset, peak size and timing between samples.

### Reproduce the comparison

Run `scripts/compare-touch --dwell iPhone` and repeat with `iPad`. Pass each light and dark directory to `python3 scripts/measure-button-press.py`. The [archived JSON](dwell) includes the capture conditions and 18 single-contact groups per file in the order above. Each contact records down and up in milliseconds from the first down, widths at offsets from the corresponding phase start, and the cumulative action count. The archive contains measurements only. The commands below replay all four sets from the repository root.

```sh
node site/scripts/replay-button-input.mjs
node site/scripts/replay-button-input.mjs --retaps evidence/interaction/apple-27/buttons/retaps/initial
node site/scripts/replay-button-input.mjs --retaps
node site/scripts/replay-button-input.mjs --dwell
```

For the paired runs we used the same replay script with the Web sources from each revision. The build IDs were `glassloom-0f2f700b30a3e727` and `glassloom-035269a76d249ad9`. Chromium 161 and Firefox 162 also passed the replay checks. These runs measure DOM geometry at a controlled clock. Physical input, frame delivery, browser activation, rendering in Rust, colour and refraction remain outside the comparison.

```sh
records="$PWD/evidence/interaction/apple-27/buttons"
for revision in f2eb34dc d56173b2; do
  work=$(mktemp -d)
  git archive "$revision" ports/web LICENSE shaders/glass.wgsl crates/glassloom/src/calibration.rs | tar -x -C "$work"
  mkdir -p "$work/site/scripts"
  cp site/scripts/replay-button-input.mjs "$work/site/scripts/"
  ln -s "$PWD/site/node_modules" "$work/site/node_modules"
  replay="$work/site/scripts/replay-button-input.mjs"
  node "$replay" "$records"
  node "$replay" --retaps "$records/retaps/initial"
  node "$replay" --retaps "$records/retaps"
  node "$replay" --dwell "$records/dwell"
done
```

## Earlier drag study

XCTest pressed three SwiftUI `.glass` buttons on the same uniform field, held for 0.5 seconds, dragged, paused for 0.45 seconds and lifted. Both iPhone 17 and iPad A16 used the 27.3 simulator (24C64). The horizontal drags ran right in light appearance and left in dark appearance. Each size also had an inside drag, an upward excursion and a diagonal excursion.

All 48 phone drags fired once. The tablet fired 18 times. For each width it accepted the inside drag and the two horizontal lifts 6 and 18 pt past the accessibility frame. It declined the horizontal lifts 32, 44 and 56 pt outside and both other excursions. **The face stayed enlarged even on the declined actions.** The 60 px feedback margin in Glassloom covers the observed horizontal range. The exact turn-off distance, switching sides in one gesture, scroll handoff and physical devices remain open. The Web control leaves activation to the browser.

### Optical comparison

The longer face dimension grew by about 16 pt across sizes. The width of each unscaled reference supplied the resting width of the Web button. Each sample below measures absolute width error in points. The replay reads the scaled span from the DOM at the recorded phase clocks and after the two holds. It checks the stationary button box separately. No finger coordinates are interpolated. Two drags exceeded the existing 100 ms alignment limit and retain only their input and action counts. The other 94 are calibration data.

| Moment | Samples | Before | Revised |
| --- | ---: | ---: | ---: |
| Press | 2,210 | 7.728 | 1.508 |
| Held | 94 | 7.529 | 0.837 |
| End of drag | 94 | 15.034 | 0.710 |
| Release | 2,200 | 3.844 | 1.279 |

WebKit 27.2 and Chromium 161 produced the table above. Firefox 162 differed by at most 0.004 pt. The baseline used the 1.13 scale, immediate exit and original spring in `f19cec89`. Actual screen timing, browser click synthesis, moving pointer feedback between endpoints, ink and shading are outside this metric.

### Reproduce

Run `scripts/compare-touch --buttons iPhone` and repeat with `iPad`. Pass each run’s light and dark folders to `python3 scripts/measure-button-press.py` and save the JSON streams as `phone-light.json`, `phone-dark.json`, `tablet-light.json` and `tablet-dark.json` in a separate folder. The reader measures both edges on the horizontal centerline and records each usable magenta timestamp once. The video can omit a stamp. Run `node site/scripts/replay-button-input.mjs` to grade this archive or append the new folder to grade another run.

## Earlier single, double and triple taps

Two sets of four recordings used the same buttons and appearances. Every tap incremented the SwiftUI action count exactly once by lift, 144 of 144. The gap between dispatch of one lift and the next down within each burst was 1.13–2.02 ms. None of the 72 interrupted releases lasted long enough for a 16 ms reading. The cyan marker identifies the contact even if its first frame is missing. The magenta marker indexes the press or release clock within that contact.

Width grew by more than 1 pt above rest in **1 of 24 singles, 4 of 24 doubles and 23 of 24 triples**. The threshold separates visible growth from edge noise in these movies. It does not establish a duration threshold for real touch. The earlier Web spring exceeded 1 pt in all 72 sequences. This explains why the held-button results alone overstate agreement on brief contacts.

The table shows mean absolute width error in points for WebKit 27.2 at the native stamps. Chromium 161 matched to the displayed precision. Firefox 162 differed by up to 0.003 pt. The two sets use the same Web build, `glassloom-b50190cdc138a6a6`.

| Capture | First press | Subsequent presses | Final release |
| --- | ---: | ---: | ---: |
| [Initial](retaps/initial) | 2.200 (125) | 7.344 (79) | 2.768 (791) |
| [Repeat](retaps) | 2.034 (121) | 6.448 (82) | 2.837 (785) |

We also tried delaying growth by 85 ms from rest, with a 170 ms spring, 0.10 bounce and no minimum pulse. This reduced mean error on the initial recordings but missed 12 of 14 sequences with visible growth in each set. The default keeps immediate feedback. A separate synthetic cancellation test catches the returning button 210 ms after lift and cancels 1 ms later. It checks continuity through the remaining compression. Re-gripping that late on a physical device remains open.

Run `scripts/compare-touch --retaps iPhone` and repeat with `iPad`. Pass each light and dark folder to `python3 scripts/measure-button-press.py --retaps` and save the four outputs using the same filenames as the drag study. Each group contains one to three taps. Down and up are milliseconds from the first delivered press in each group. Width readings are relative to the corresponding press or lift. Each action count is cumulative within its appearance.
