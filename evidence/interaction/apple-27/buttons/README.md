# Glass button press, drag and lift

## Short presses

The [short-press study](retaps/brief/README.md) compares single, double and triple taps on four new simulator runs. The revised return reduced isolated width error and corrected four oversized pulses. The second and third presses still show large misses. See the [native onset audit](retaps/onset/README.md) for the first visible frame of the second press.

## Earlier rapid re-grips

On [fresh simulator recordings](retaps/validation/) the mean absolute width
error during second and third presses fell from **3.015 to 1.791 pt**. The
95th percentile fell from **12.670 to 7.998 pt**. Third presses account for
the gain. Second presses still miss some early growth. All 72 SwiftUI taps
activated once.

We used the initial and repeat sets to compare responses, then fixed the
parameters before scoring the fresh recordings. Each set covers three label
widths, both appearances and an iPhone 17 and iPad A16 on iOS and iPadOS
27.3 (24C64). XCTest delivered single, double and triple taps in portrait
with standard motion. WebKit 27.2 replayed those timestamps using the
mounted Web button. The linked reports also include Chromium 161 and Firefox
162. Errors are absolute differences in points at the recorded frame times.

| Input | Frames | Earlier MAE → revised | Earlier p95 → revised |
| --- | ---: | ---: | ---: |
| [Initial](retaps/initial-comparison.txt), second and third | 79 | 3.066 → 2.084 | 13.733 → 10.013 |
| [Repeat](retaps/repeat-comparison.txt), second and third | 82 | 4.453 → 3.443 | 14.187 → 12.368 |
| [Fresh](retaps/validation-comparison.txt), second and third | 82 | 3.015 → 1.791 | 12.670 → 7.998 |
| Fresh, second only | 46 | 1.673 → 1.673 | 9.703 → 9.703 |
| Fresh, third only | 36 | 4.730 → 1.942 | 13.133 → 7.682 |
| Fresh, final return | 826 | 0.764 → 0.595 | 3.333 → 2.435 |
| Fresh, all phases | 1,030 | 0.866 → 0.633 | 4.308 → 2.531 |

Fresh phone error across all phases fell from 0.795 to 0.580 pt and
tablet error from 0.939 to 0.687 pt. WebKit and SwiftUI agreed about
growth above 1 pt on 30 of 36 sequences in both builds. Four singles
grew too much and two doubles grew too little. Look at the long iPhone
label in light mode for a large miss on the second press. No stamped
frame fell inside the 1.092–2.096 ms interruptions. The study leaves
longer gaps, physical touch, tint and refraction open.

### How the face catches up

On a new grip the [Rust](../../../../crates/glassloom/src/button/pressure.rs)
and [Web](../../../../ports/web/spring.mjs) models keep position and velocity.
A slowly moving, slightly raised face now takes up part of the remaining
distance sooner. Given normalized lift `h` and velocity `v` per second, the
fraction is `min(1, 2√max(0, h − 0.020 |v|))`. Discounting 20 ms of travel
keeps a fast reversal free to compress. Multiply the fraction by the
critically damped response `1 − (1 + u) exp(−u)`, with `u` equal to elapsed
milliseconds divided by 12.5. Apply this only to the gap left by the
ordinary rise. The added displacement and speed both start at zero.

This fitted response uses no tap count, size or device thresholds. From rest
it contributes zero. The two sets of holds and the 94 eligible drags retained
their earlier scores. Rust and Web predicted the same width gain within
0.000001 pt at 10,105 stamped readings, including the [side exits](exits/README.md). That comparison covers the motion
model. The Web label scales with its face and the Rust label stays fixed.
The [Web interruption checks](../../../web/contact-interruptions/) and
[AppKit replay](../../touch/macos/button-returns/) exercise input routing separately.

### Repeat and inspect the frames

The built-in repeat check grades second and third presses separately.
Passing an explicit archive reports its errors without the repeat thresholds.
For all groups the replay also queues contacts until the next recorded frame
and checks width, pressure and pending frames against ordinary delivery.

```sh
records="$PWD/evidence/interaction/apple-27/buttons"
node site/scripts/replay-button-input.mjs --retaps
for revision in fb4308fa 9188f74a; do
  work=$(mktemp -d)
  git archive "$revision" ports/web LICENSE shaders/glass.wgsl crates/glassloom/src/calibration.rs | tar -x -C "$work"
  mkdir -p "$work/site/scripts"
  git show 9188f74a:site/scripts/replay-button-input.mjs > "$work/site/scripts/replay-button-input.mjs"
  ln -s "$PWD/site/node_modules" "$work/site/node_modules"
  replay="$work/site/scripts/replay-button-input.mjs"
  for group in retaps/initial retaps retaps/validation; do
    node "$replay" --retaps "$records/$group"
  done
done
```

To make the offline viewer, follow the [capture instructions](retaps/validation/)
first. Use the same `phone`, `tablet` and `out` variables. Each of the twelve
triple sequences includes a resting crop and the first presentation of each
clock marker. The extractor rechecks every width. The viewer draws the
analytical model at those stamps, before browser layout rounding.

```sh
python3 scripts/extract-button-retaps.py --phone "$phone" --tablet "$tablet" \
  --measurements "$out" --output "$out/frames"
git show fb4308fa:ports/web/spring.mjs > "$out/earlier.mjs"
node scripts/review-button-retaps.mjs "$out/frames" "$out/earlier.mjs" "$out/retaps.html"
```

## Return during a rising press

The previous spring carried the face too far after some intermediate presses. On a [new set of 72 holds](transitions), accounting for speed at lift reduced mean absolute width error from **2.263 to 1.553 pt**. The 95th percentile fell from **8.208 to 5.354 pt**. These results compare WebKit 27.2 with SwiftUI at all 2,305 common video stamps, including the unchanged press phase.

The new return preserves incoming size and velocity. Let `h` be the fraction of full growth and `v` its velocity per second at lift. The return uses `ω = 2π / 0.380 + 2√max(0,h) × max(0,v)` radians per second, with 0.48 bounce. We reuse the press curve’s gain and evaluate it once at lift. At rest or while descending, the original 380 ms spring applies. No width, device or requested duration enters the equation. This is a Glassloom approximation.

We selected the rule using the phone’s earlier drag presses, initial rapid taps and first six holds. We then checked the earlier tablet recordings and repeat taps, which we had seen during the previous study. The new trials below were withheld until the rule was fixed. XCTest pressed each of the three SwiftUI buttons in light and dark on the same iOS 27.3 and iPadOS 27.3 simulators (24C64). All 72 fired once. Both Web versions and SwiftUI exceeded 1 pt of growth in every trial.

| New holds | Samples | MAE before → after, pt | p95 before → after, pt |
| --- | ---: | ---: | ---: |
| iPhone 17 | 1,157 | 2.370 → 1.599 | 8.499 → 5.391 |
| iPad A16 | 1,148 | 2.154 → 1.507 | 7.730 → 5.297 |

The following rows isolate the return. The recordings store the requested order in `conditions.requestedDwellMs`. Replay uses each delivered lift time. Each row combines 12 trials in the order recorded.

| Requested ms | Delivered ms | Release stamps | Release MAE before → after, pt | Release p95 before → after, pt |
| ---: | ---: | ---: | ---: | ---: |
| 155 | 152.0–187.6 | 282 | 3.121 → 1.700 | 9.119 → 5.069 |
| 75 | 88.3–99.5 | 283 | 1.118 → 1.102 | 3.251 → 3.409 |
| 205 | 215.7–232.3 | 282 | 2.569 → 2.563 | 8.750 → 8.750 |
| 115 | 116.4–135.6 | 282 | 2.494 → 0.932 | 7.450 → 2.817 |
| 175 | 182.6–199.7 | 282 | 2.282 → 1.426 | 7.328 → 5.180 |
| 135 | 149.5–170.1 | 282 | 3.460 → 1.524 | 10.356 → 4.323 |

The largest gains occur when the face is still rising quickly. The 75 ms return’s p95 worsened slightly and the 205 ms p95 stayed high. The six earlier holds improved from 1.577 to 1.343 pt MAE and 6.844 to 5.729 pt p95. Initial rapid taps improved from 0.925 to 0.885 pt MAE and 4.274 to 4.244 pt p95. The repeat improved from 1.077 to 1.001 pt MAE and 4.580 to 4.406 pt p95. Those gains came on release. The second and third presses still had a repeat p95 of 14.187 pt. Visibility agreement stayed at 64 of 72 rapid sequences and 70 of 72 earlier holds. All four drag phases retained their previous scores.

The numbers measure the inner span’s width at recorded times. A simulator movie can miss frames. The comparison leaves physical input, actual display latency, the tint, refraction, browser action dispatch and motion between readings unverified. A separate synthetic regression presses at 0 ms, cancels at 150 ms, catches the descending button at 215 ms and lifts again at 235 ms. The new press keeps the visible compression through the turn.

### Reproduce the return comparison

Run `scripts/compare-touch --transitions iPhone` and repeat with `iPad`. Pass each light and dark directory to `python3 scripts/measure-button-press.py` and store the outputs under the four names in [transitions](transitions). Use `node site/scripts/replay-button-input.mjs --dwell evidence/interaction/apple-27/buttons/transitions` to replay the archive. Files without the requested times use the six durations of the [earlier holds](dwell).

The paired runs used the same base package, changing only `spring.mjs`. The build IDs were `glassloom-c83b0ae5986e366b` and `glassloom-ba171a090fd2f665`. Chromium 161 and Firefox 162 also passed the replays.

```sh
records="$PWD/evidence/interaction/apple-27/buttons"
for revision in 5dcf9497 728c99b9; do
  work=$(mktemp -d)
  git archive 5dcf9497 ports/web LICENSE shaders/glass.wgsl crates/glassloom/src/calibration.rs | tar -x -C "$work"
  git show "$revision:ports/web/spring.mjs" > "$work/ports/web/spring.mjs"
  mkdir -p "$work/site/scripts"
  git show fb4308fa:site/scripts/replay-button-input.mjs > "$work/site/scripts/replay-button-input.mjs"
  ln -s "$PWD/site/node_modules" "$work/site/node_modules"
  replay="$work/site/scripts/replay-button-input.mjs"
  node "$replay" --dwell "$records/transitions"
  node "$replay" --dwell "$records/dwell"
  node "$replay" --retaps "$records/retaps/initial"
  node "$replay" --retaps "$records/retaps"
  node "$replay" "$records"
done
```

## Earlier continuous touch response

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
  git show fb4308fa:site/scripts/replay-button-input.mjs > "$work/site/scripts/replay-button-input.mjs"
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

See also the [32 short and long holds](exits/README.md) with excursions up to 64 pt on either side.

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
