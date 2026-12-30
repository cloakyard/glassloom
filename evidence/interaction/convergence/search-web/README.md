# Search expansion on the Web

**The field keeps its lift when a held Search button opens.** A 220 ms hold raised the phone button from 62 to 78 CSS pixels high. One millisecond after release, the old field had already shrunk to 62 px. The new field measured 77.98–78 px in Chromium, Firefox and WebKit. Its tap target stayed inside the original button bounds.

## Edge errors

We compared three SwiftUI taps with the same programmatic launch in three browsers. Across 1,368 horizontal edge readings, **mean absolute error fell from 2.26 to 2.14 CSS pixels**. The largest difference is still 36.25 px on the first repeat, when the tab group contracts too far at 50 ms. On the original take both field edges are within 2 px at the inward pull (101.7 ms) and overshoot (196.7 ms).

| SwiftUI tap | Previous mean | New mean | Previous maximum | New maximum | Time of new maximum |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Original](../search-apple/expansion.csv) | 2.039 | 1.837 | 29.77 | 18.77 | 33.3 ms |
| [Repeat 1](../search-apple/repeats/1/expansion.csv) | 3.053 | 2.902 | 38.03 | 36.25 | 50 ms |
| [Repeat 2](../search-apple/repeats/2/expansion.csv) | 1.679 | 1.682 | 29.77 | 18.43 | 33.3 ms |

The second repeat improved at the worst frame but its mean rose by 0.003 px. Compare the [previous package](launch-before.json) with the [new package](trajectory.json) for each edge, browser and timestamp of maximum error. Signed error is Web minus SwiftUI. The [earliest run](before.json) predates both launch adjustments and used the original take alone.

## Method and limits

The [SwiftUI reference](../search-apple/README.md) and [two repetitions](../search-apple/repeats/README.md) used portrait XCTest taps on iPhone 17 simulators running iOS 27.3. The [browser test](../../../../site/scripts/test-tab-search.mjs) used Playwright on macOS 27.3.1 at 402 × 874 CSS pixels and 3× scale. Each take contributes 38 timestamps × four edges × three browsers. All four edges were measurable at each nonnegative timestamp. We kept repeated positions, gave every observation equal weight and used one CSS pixel per point.

The timing test starts the Web clock at selection without a preceding press. It advances to the union of the three sets of presentation timestamps (0–593.3 ms) and reads the outer edges of both the rail and field with `getBoundingClientRect()`. The native clock starts at the last sampled frame before the tab group contracts by more than 10 pt. At 33.3 ms the native rail edge varies by 36 pt between takes. There is no measured touch-down time. We kept each original timestamp and used these recordings for tuning. A new device and unseen gestures are needed for independent validation.

The first 40 ms of the default 400 ms launch now accelerate from rest. For normalized time *u* in this interval, multiply elapsed time by *u³(4 − 3u)* and spring velocities by its clock rate *u³(16 − 15u)*. The rate reaches one when the ordinary spring resumes. A reversal takes both edge velocities from the current sample. The [Rust controller](../../../../crates/glassloom/src/navigation/search.rs) and Web use the same response.

## Holding, reversing and changing input

[Pointer routing during the first 40 ms](routing/README.md) now keeps the field above Back during the tablet handoff. An invisible destination can no longer dismiss Search. Across 72 early clicks and emulated taps, premature dismissals fell from 72 to zero. All 36 later Back and Close actions worked.

The [pressure test](../../../../site/scripts/test-search-pressure.mjs) uses synthetic touch and a controlled clock on the packaged Coastline page with an opaque surface. The compact field inherits the rendered button scale while it replaces the button. The extra size fades out by halfway through the fold. At 8.33 ms the field was 77.52 px high. At 16.67 ms it was 73.39–73.40 px. A probe at x = 315 missed the input and one at x = 350 hit it on the first 1 ms sample. The test mirrors both probes in right-to-left layout and checks cancellation, retry and reduced motion.

The [same ten inputs](../../../../crates/glassloom/tests/tab-search.json) interrupt selection, editing and return at phone and tablet widths. The [Rust replay](../../../../crates/glassloom/tests/tab_search.rs) and three browser engines check progress within 0.00001 and field edges within 0.05 logical pixels in both directions. The browser also checks focus, single change delivery, missing or stale animation frames, disabled controls and equal progress at shared 60 and 120 Hz timestamps. At 2,560 px wide, the trailing edge previously traveled 5.31 px offscreen. It now stays at least 4 px inside. The optional desktop Close stays 8 px from the field during direct expansion.

In the [mixed-input replay](modality/README.md), the packaged dock now activates exactly once after a touch, Escape and a held Space. Chromium sometimes clears the active button without delivering its click. Recovery waits for native activation first. The test also covers a keyboard interruption during a held tablet tab, including the destination of the interrupted flight.

The native samples use thresholded outlines. DOM bounds omit refraction, shadows and ink. Neither test measures presentation latency. Tablet motion, keyboard travel, reversals against SwiftUI, dark appearance and physical touch still need separate checks.

## Navigation pressure

The [updated Web and Rust response](onset/README.md) brings all six repeated Back contacts within the 0.8 px mean radius limit. The following measurements describe the earlier response.

Two [additional iPhone runs](../search-apple/back/phone/repeats/README.md) supplied six unseen Back contacts. Mean radius error fell from 2.529 to 0.390 px on those 77 samples. The first tap averaged 0.889 px, exceeding the 0.8 px calibration limit. Six initial Search presses showed a second rise before expansion. Their exact release times remain unknown.

Back and Close have 48 pt resting faces on the recorded iPhone 17 running iOS 27.3. SwiftUI raises the rim earlier than on a standalone button. Search, Back and Close now use one direct-touch spring with a 260 ms period and 0.38 bounce. The longer side still gains 16 pt at rest under pressure. Tint has its own timing. Mouse, keyboard, pen and explicitly customized springs retain their original responses.

The [comparison](navigation-pressure.json) uses 58 samples from three [Back](../search-apple/back/phone/trace.csv) and two [Close](../search-apple/close/close.csv) contacts. The measured mean absolute radius difference across samples fell from about 3.21 to 0.40 CSS px. Peak error fell from 7.01 to 2.29 px. Each browser produced the same rounded errors in both reading directions.

| Contact and inferred duration | Samples | Earlier mean error | New mean error |
| --- | ---: | ---: | ---: |
| Back, 100 ms | 8 | 3.27 | 0.63 |
| Back, 95 ms | 8 | 3.03 | 0.64 |
| Back, 330 ms | 21 | 2.09 | 0.11 |
| Close, 140 ms | 10 | 4.47 | 0.66 |
| Close, 145 ms | 11 | 4.29 | 0.38 |

The [browser replay](../../../../site/scripts/test-search-pressure.mjs) starts at the last frame within 0.2 pt of resting radius and includes the inferred release. It uses the upper rim extent for Back and rim radius for Close. One CSS px represents one point. This is calibration on the same contacts used to select the response. A controlled browser clock and opaque DOM geometry cannot measure touch latency or optical borders on a device. New contacts and a separate Search press recording are still needed.

The [Rust controller](../../../../crates/glassloom/src/navigation/pressure.rs) and browser test also follow a 160 ms press, re-grip at 380 ms during compression and cancellation at 525 ms. Both check the return to a 24 pt radius with no tint by 850 ms. The [tablet lens](tablet/README.md) has a separate test for the submitted glass geometry.

## Back before editing

On iPhone 17 with iOS 27.3, the [two SwiftUI taps](../search-apple/back/README.md) returned halfway in 61–63 ms. Close with the keyboard open took 91–95 ms. Compact Back now uses a 260 ms spring period with 0.18 bounce after selection has settled. Its leading plate inherits the measured button lift. Both inner edges continue past the resting position, then return together. The rail gains up to 3 px and the field narrows by up to 4 px. The button keeps its original hit area.

The [measured differences](back.json) compare `glassloom-c7d326642df4b8ab` with `glassloom-ce8d5e4c4f8d543e`. Each number below is the largest mean absolute error across Chromium 161, Firefox 162 and WebKit 27.2, including mirrored runs. The replay uses a 402 × 874 CSS px viewport on macOS 27.3.1.

| Inner edge | Before | Current | Worst current sample |
| --- | ---: | ---: | ---: |
| Search, tap | 19.56 px | 1.42 px | 10.86 px |
| Search, hold | 17.58 px | 1.49 px | 10.25 px |
| Rail, tap | 21.43 px | 2.10 px | 19.28 px |
| Rail, hold | 18.84 px | 2.23 px | 17.89 px |

The [test](../../../../site/scripts/test-search-pressure.mjs) dispatches a 100 ms synthetic touch for each tap and a 300 ms hold on an opaque surface. The desktop clock starts at release. SwiftUI starts on the last frame before the row expands. We retain both tap sequences, including repeated positions, and sample all 29 hold timestamps. Five hold samples have merged inner rims and contribute only outer edges. This gives 54 tap and 24 hold observations per inner edge in each browser and direction.

The captures also informed the fit. The replay checks 374 reversal times, shared 60 and 120 Hz samples, custom durations and reduced motion. It cannot establish physical touch latency. The short Web tap only reached a 24.67 px radius at release, versus 28.67–29 pt in SwiftUI. The outer rail still misses by up to 13.47 px on a hold. The [tablet recording](../search-apple/back/README.md) uses a separate top toolbar and needs its own moving comparison.

To repeat with a prior unpacked package, set `GLASSLOOM_WEB_PACKAGE` to the current package and run `node site/scripts/test-search-pressure.mjs --compare /path/to/previous/glassloom-web target/back.json`.

### Interrupting compact Back

The [paired traces](interrupted.csv) compare `glassloom-9ef6369ef6f7635e` and `glassloom-28a28d4ebb57ae48`. Only `tab-search.mjs` changed between these packages. On macOS 27.3.1, the [same test](../../../../site/scripts/test-search-pressure.mjs) replayed a synthetic 100 ms Back press in both reading directions on Chromium 161, Firefox 162 and WebKit 27.2. It widened the dock from 402 to 820 CSS px 219 ms after release and restored it 8 ms later. The clock stayed fixed between the compact layout and its next animation callback.

| Measured displacement | Before | After |
| --- | ---: | ---: |
| Wide Search button relative to its field | 3.91–3.92 px | 0 px |
| Compact field width change at the same timestamp | 3.98 px | 0 px |
| Field width change on Escape | 1.33 px | 0 px |
| Excess field width 68 ms after Escape | 9.35–9.36 px | 0 px |

Search reopened at 227 ms and received a synthetic Escape 8 ms later. The field now keeps its compression until it first reaches rest. The Web spring passed 1,369 interrupted returns across 0–10 ms delays. The Rust controller checked both reading directions at 0, 4 and 8 ms. These checks measure continuity and hit geometry. The [SwiftUI recordings](../search-apple/back/README.md) cover uninterrupted returns on iOS 27.3 and iPadOS 27.3. The split resize and immediate dismissal have no captured Apple counterpart, and physical touch latency remains unmeasured.

## Closing above an overlay keyboard

The [controlled replay](close.json) compares two Coastline builds with the [two iPhone 17 SwiftUI recordings](../search-apple/close/README.md). The browser supplies an overlay keyboard that vanishes in one geometry update. The field previously fell the entire 308 px on release. It now starts at y = 514 and follows the Close spring toward y = 822. The magnifier and Close share a final center. The returning tab row clips its contents to the rail and stays inert while invisible.

| Mean absolute difference from SwiftUI | Previous | Current | Largest current difference |
| --- | ---: | ---: | ---: |
| Horizontal center | 6.23–6.24 px | 0.62 px | 1.30 px |
| Vertical center | 176.75–176.76 px | 8.20 px | 28.52 px |
| Radius | 9.64 px | 0.91 px | 1.75 px |

These are CSS pixels against SwiftUI points at 402 × 874. Each direction in each browser contributes 34 comparisons, including repeated positions. The [test](../../../../site/scripts/test-search-pressure.mjs) uses opaque rendering, synthetic touch, a 220 ms hold and a controlled clock on macOS 27.3.1. The browser clock starts at pointer release. The SwiftUI clock starts on the last frame before the keyboard moves. The return period of 360 ms was chosen using these recordings. The comparison describes that fit. A new recording is needed to test generalization.

For each visible tab row, the test checks clipping and an 8 px gap to the field, with 0.1 px rounding tolerance. The previous row failed at all 34 timestamps. The new row passed all 34 in both directions on Chromium, Firefox and WebKit. This checks the clipping rule and control geometry. The [iPhone WebKit movie](../search-mobile/README.md#return-from-editing) shows what happens when the browser also pans the page. It has a different starting height and tap duration.

Run from the repository root after installing the site dependencies and browsers. Supply extracted Web package directories to repeat both measurements, or omit the arguments and environment variable to test a fresh build.

```sh
GLASSLOOM_WEB_PACKAGE="$NEW_PACKAGE" node site/scripts/test-search-pressure.mjs \
  --compare "$OLD_PACKAGE" target/search-close.json
```

## Search material on a matched background

Coastline’s light appearance now uses one neutral wash on the tab plate, expanding field and separate caps. A translucent black selection lets the backdrop influence its hue. Across **35 patches on four backgrounds**, mean absolute channel error fell from 15.45 to 5.16 levels out of 255. The largest difference fell from 54 to 29.

The first attempt used a blue wash and selection. It came closest on the original blue fixture. On sand the selected tab lost 73 red levels compared with SwiftUI. We switched to the neutral treatment after seeing this result. All five comparisons improved from the original baseline. The final colors still need an independent test on unseen backgrounds.

| Background and device | Original | Blue tint | Neutral wash |
| --- | ---: | ---: | ---: |
| Blue, iPhone | 17.43 | 2.00 | 4.67 |
| Blue, iPad | 18.24 | 1.67 | 6.24 |
| Gray, iPhone | 13.95 | 6.43 | 2.71 |
| Sand, iPhone | 9.38 | 12.14 | 5.10 |
| Plum, iPhone | 18.24 | 10.14 | 7.10 |

Each value is the mean of 21 absolute differences, with equal weight for each red, green and blue channel in seven 6 × 6 pt patches. Compare the original blue fixture [before](wash-before.json), [with blue tint](wash-tinted.json) and [with the neutral wash](wash.json). The three [other SwiftUI fixtures](../search-apple/backgrounds/README.md) have matching [original](other-before.json), [tinted](other-tinted.json) and [neutral](other.json) reports. Each records the HTML digest. The glass module stays fixed across these comparisons.

The [paired probe](../../../../site/scripts/measure-search-glass.mjs) replaces the landscape painter in memory. It checks that browser and simulator background pixels agree on every row before measuring each channel’s median away from text, shadows and rims. For the focused phone field it aligns the bar to its native row because desktop Chromium has no software keyboard.

The [native rows](../search-apple/README.md) used portrait XCTest taps on iOS and iPadOS 27.3 simulators. The Web test used synthetic touch in Chromium 161.0.8219.4 on macOS 27.3.1, M2 Max, hardware WebGPU at matching 3× and 2× scale. These settled patches leave text contrast, bevels, moving pixels, photos, dark appearance and physical displays open.

## Glass submission cadence

On a Mac with Apple M2 Max, the tablet Search control moved across the toolbar in 33 sampled steps, but its refracted layer drew only 17 times. A translation leaves the size unchanged. The browser therefore sent no resize signal. When the animation ran before an already scheduled surface paint, that paint consumed the latest request. A moving layer can now request a geometry check for the next display tick. The first press also schedules a paint alongside the first movement.

The [original](queue-before.json) and [first corrected](queue.json) WebGPU traces cover three measured repetitions per viewport after one warmup. The table counts style updates and GPU queue submissions during the one second after each click. Intervals exclude gaps between gestures. Each idle window starts after the measured second and lasts at least 250 ms.

| Viewport and action | Previous submits / updates | Current submits / updates | Median submit gap before → after | p95 gap before → after |
| --- | ---: | ---: | ---: | ---: |
| 402 × 874 at 3×, select | 95 / 98 | 99 / 99 | 16.6 → 16.6 ms | 18.2 → 17.5 ms |
| Phone, edit | 30 / 33 | 33 / 33 | 16.6 → 16.7 ms | 17.1 → 17.3 ms |
| Phone, close | 75 / 75 | 75 / 75 | 16.7 → 16.7 ms | 18.2 → 17.2 ms |
| 820 × 1180 at 2×, select | 51 / 99 | 99 / 99 | 33.3 → 16.7 ms | 33.6 → 17.0 ms |
| Tablet, edit | 30 / 33 | 33 / 33 | 16.6 → 16.6 ms | 16.9 → 17.0 ms |
| Tablet, close | 75 / 75 | 75 / 75 | 16.7 → 16.7 ms | 17.0 → 17.2 ms |

The revised app submitted 414 times for 414 position updates and zero times across 18 idle windows. The first tablet submission after selecting Search moved from 33.4–33.6 ms to 16.6–17.0 ms. Some short intervals varied between runs. The extra renders during travel increase active GPU work. The [controlled clock regression](../../../../site/scripts/test-inspection.mjs) checks WebGPU submissions and WebGL 2 drawing at eight successive steps per rate, followed by rest, at simulated 60 and 120 Hz.

Both measurements used headless Chromium 161.0.8219.4 with synthetic taps, macOS 27.3.1 and an Apple Metal 3 adapter confirmed on the active canvas. The [probe](../../../../site/scripts/measure-search-cadence.mjs) observes spring coordinates and timestamps calls to the WebGPU queue. It does not measure GPU completion, pixels presented to the display, physical touch latency or SwiftUI performance. The measurements were taken during other development tests and need repetition on isolated phone and tablet hardware.

### Press and release before a click

On `glassloom-9073601a6dee7105` the [controlled replay](../../../../site/scripts/test-inspection.mjs) checks a 220 ms phone hold and a quick tablet tap. At simulated 60 and 120 Hz on WebGPU and WebGL 2, the first draw saw that tick’s final fold and lift values for 64 of 64 samples. The phone field stayed above 70 px high through the first tick. After settlement the next tick produced zero draws and left no callbacks scheduled. The observations cover JavaScript submission order. A display trace is still needed to check which pixels the user saw.

A later change to the shared button scheduled its release paint before the browser delivered the Search click. A plain scripted click skipped this step. The queue kept running at display cadence but the shader received the previous position. The [regression test](../../../../site/scripts/test-inspection.mjs) now sends the pointer press and release before the click and compares the position at the first draw with the position at the end of each tick.

Before the fix all eight 60 Hz WebGPU steps used a stale position and one extra draw ran after settling. The bar now queues its transition between button feedback and the surface paint. All eight steps were current at 60 and 120 Hz on WebGPU and WebGL 2, followed by zero draws at rest.

The live [before](pressure-first.json) and [after](pressure-synced.json) runs used the hardware and viewport settings above. The phone dismisses with Close. On the updated tablet layout, Escape returns to the tabs.

| Touch phase | Style updates | Queue calls before → after | Time between last style update and last queue call before → after |
| --- | ---: | ---: | ---: |
| Phone selection | 99 | 102 → 99 | 15.7–16.9 → 0.3–0.5 ms |
| Phone Close | 75 | 78 → 75 | 15.7–16.5 → 0.7 ms |
| Tablet selection | 99 | 102 → 99 | 15.9–17.1 → 0.5–0.8 ms |

The other three phases had as many calls as updates in both runs. Total queue calls fell from 426 to 417 for 417 updates. Median submission intervals were 16.6–16.7 ms, with p95 of 17.4–18.6 ms across the six phases. No interval exceeded 25 ms in the updated sample. All 18 idle windows remained quiet. Mutation observers run at the end of a callback, so the small positive differences above are approximate. Only the controlled test inspects the actual position at submission.

### Live queue timing after handoff changes

The [handoff run](handoff-cadence.json) used `glassloom-9073601a6dee7105`, headless Chromium 161.0.8219.4 and hardware WebGPU. After warmup, three cycles of selection, editing and return per viewport produced 417 submissions for 417 motion updates and none across 18 idle windows. No measured gap within a gesture exceeded 19 ms. The table gives p95 time between submissions in milliseconds.

| Viewport | Select | Edit | Return |
| --- | ---: | ---: | ---: |
| 402 × 874 at 3× | 18.2 | 18.7 | 17.5 |
| 820 × 1180 at 2× | 17.6 | 18.0 | 18.3 |

The browser consumer suite ran concurrently. These gaps exceeded 16.7 ms at p95. The probe does not measure display presentation time, actual missed refreshes or performance relative to SwiftUI.

### Live queue timing after the Close changes

The [repeat](close-cadence.json) used the same Mac, browser and three cycles per viewport with `glassloom-c7d326642df4b8ab`. WebGPU received 399 submissions for 399 observed position updates. All 18 idle windows stayed quiet. The shorter return used 66 updates on the phone layout and 69 on the tablet, down from 75 each. The following intervals are p95 milliseconds between queue submissions.

| Viewport | Select | Edit | Return |
| --- | ---: | ---: | ---: |
| 402 × 874 at 3× | 17.5 | 17.2 | 17.2 |
| 820 × 1180 at 2× | 17.3 | 17.5 | 17.4 |

The longest measured interval was 18.6 ms. The browser consumer and inspection suites ran concurrently. Changing the spring changes the number of samples per gesture. These counts cannot establish lower cost per frame or a performance advantage over SwiftUI.

### Back landing and idle work

Three measured select-and-return cycles after warmup on each viewport used real Chromium 161 WebGPU submissions on M2 Max, macOS 27.3.1. Playwright supplied synthetic taps. The [first implementation](back-clipped.json) clipped the negative part of the spring at rest. In all three phone returns, two small updates arrived after a quiet interval of about 218 ms. This was a gap in motion updates, not a GPU stall.

The [revised landing](back-cadence.json) exposed the rebound and stopped before the next crossing. Compact Back submitted 66 times for 66 updates, up from 39 for 39. Its p95 gap was 17.6 ms, maximum 18.0 ms. The extra work draws the visible rebound. All four phases together submitted 331 times for 331 updates and stayed quiet across 12 idle windows. The tablet Back p95 was 18.7 ms.

The [ordinary Close recheck](close-recheck.json) used the same build and method. It recorded 401 submissions for 400 updates, including one extra submission in the wide return, and zero submissions across 18 idle windows. The longest gap was 18.4 ms. Neither trace measures GPU completion or display presentation. Hardware presentation at 60 and 120 Hz and a matched SwiftUI trace remain open.

### Navigation pressure and the submission queue

A [Back run](navigation-back.json) and [Close run](navigation-close.json) with `glassloom-fddb01f7b9b04c35` recorded 330 submissions for 330 updates and 399 for 399 respectively. No submissions occurred in the 30 idle windows. The longest gap was 19.4 ms. These tests use the Back button or dismiss editing. The [tablet return](tablet/README.md) instead presses a tab and compares the actual submitted lens with that frame’s geometry.

### Checking pauses against browser frames

On `glassloom-ba4d20d544de8c85`, [Back](cadence/back.json) recorded 326 submissions for 326 updates. [Close](cadence/close.json) recorded 399 for 399. All 30 idle windows were quiet. In the first measured compact selection, updates paused for 98.9 ms (47.4 to 146.3 ms after activation). Queue submissions paused for 99.3 ms (47.9 to 147.2 ms). This was the only gap over 25 ms. The original observation cannot distinguish late browser callbacks from work inside the page.

A second pass added an independent animation callback during each active one-second sample. [Back](cadence/back-frames.json) recorded 330 updates and [Close](cadence/close-frames.json) recorded 399. There were 729 submissions in total and none across 30 idle windows of 250 ms. The longest interval between submissions was 18.8 ms. The longest interval between browser callbacks was also 18.8 ms. The original pause did not recur. Other development work was running during these measurements. Neither pass establishes the cause of the pause or measures a physical display.

The `glassloom-0e13aa3f48e8caa2` repeat recorded 330 submissions for 330 updates on [Back](cadence/return-back.json) and 399 for 399 on [Close](cadence/return-close.json). The longest interval was 18.4 ms with no draws in the 30 idle windows. These button paths do not exercise the longer tablet landing.

Use `--frames` to include the callback timestamps. Each phase’s `gaps` lists submission intervals over 25 ms, the cycle number starting at one, and any callbacks and updates strictly inside that interval. A callback very near an endpoint may be part of the same frame. Adding the callback can affect timing. The callback loop stops before the idle check.

Run `node site/scripts/measure-search-cadence.mjs --back > target/back-cadence.json`. Omit `--back` to measure editing and Close. Use `--summarize target/back-cadence.json` to recompute the interval statistics from the saved samples.

### Cost of the tablet return

Run `node site/scripts/measure-search-cadence.mjs --frames --tab-return > target/landing.json` to follow a real-time Search to Guide switch at 820 × 1180 CSS px and 2×. The test uses Chromium touch events on the packaged Coastline page. It requests 65 ms between sending down and up. The following M2 Max WebGPU results use the observed event times. Each column combines three returns after a warm-up, with a one-second observation from down and a 250 ms idle window for each return.

| Return to Guide | [Earlier](cadence/tab-before.json) | [Revised](cadence/tab-return.json) |
| --- | ---: | ---: |
| Observed contact | 85.1–85.5 ms | 84.2–87.0 ms |
| Last face transform after up | 147.6–148.0 ms | 614.6–615.4 ms |
| Changes to bar coordinates | 69 | 69 |
| Changes to the face transform | 42 | 126 |
| Queue submissions | 93 | 126 |
| p95 submission interval | 16.8 ms | 18.2 ms |
| Maximum submission interval | 16.9 ms | 18.7 ms |
| Idle submissions | 0 | 0 |

The [longer landing](tablet/README.md#full-landing-and-recovery) cost 11 additional submissions per return on average. Counting only changes to the bar would miss the continuing squeeze and recovery. A style observer records changes to the inner face transform without reading layout. Changes to pressure, bar coordinates, compositor motion and the renderer can coincide. Matching event counts alone cannot prove frame alignment. These measurements stop at the WebGPU queue. They do not measure GPU completion, display presentation, energy or physical touch latency. Other development tests ran concurrently.

### Recheck after the touch changes

The same M2 Max and browser on `glassloom-ee23b82b94815bfd` recorded
[330 Back](cadence/touch-back.json) and [399 Close](cadence/touch-close.json)
queue submissions against 729 bar updates. The longest submission
interval across those paths was 18.3 ms. The [tablet path](cadence/touch-tab.json)
again needed 126 submissions for three returns to Guide. The p95 interval
was 17.9 ms and the longest was 18.5 ms. All 36 idle windows stayed
quiet. These measurements include concurrent validation work. Neither
the browser callbacks nor the queue timestamps measure actual scanout.

### Nine tablet returns after the width change

[One](cadence/transit-1.json), [two](cadence/transit-2.json) and [three](cadence/transit-3.json) each replayed three Search to Guide returns under Chromium WebGPU on the M2 Max. The live clock recorded 126 submissions per run, 42 per gesture, as before. The p95 submission intervals were 17.2, 17.0 and 17.0 ms. The longest gap was 18.4 ms. All idle windows recorded zero submissions. These samples end at the queue, so they cannot establish a display deadline or a speed advantage over SwiftUI. See [matching positions](tablet/repeats/README.md#width-at-the-same-position) for the controlled geometry comparison.

## Reproduce

From the repository root, install the test dependencies once and run the public package test.

```sh
npm ci --prefix site
site/node_modules/.bin/playwright install chromium firefox webkit
mkdir -p target
node site/scripts/test-tab-search.mjs --trajectory target/search-trajectory.json
node site/scripts/test-search-pressure.mjs
cargo test --locked -p glassloom --test tab_search
```

The test builds a temporary Web package by default. Set `GLASSLOOM_WEB_PACKAGE` to an existing unpacked package directory to reuse that build. Omit `--trajectory` to run all checks without writing a report. To measure an older extracted package without applying the newer acceptance tests, use the separate measurement mode. The previous report used `glassloom-9aba795972f1d166` from the ZIP starting `dd763b3aab21`.

```sh
GLASSLOOM_WEB_PACKAGE=/path/to/older/glassloom-web \
  node site/scripts/test-tab-search.mjs --measure-opening target/launch-before.json
```

On a machine with hardware WebGPU, capture real browser timestamps or recalculate summaries from a saved trace. The timing probe launches its own browser without a server.

```sh
node site/scripts/measure-search-glass.mjs > target/wash.json
node site/scripts/measure-search-glass.mjs --backgrounds > target/other.json
# For the two earlier host styles, repeat either command with
# --baseline or --blue-tint in a clone with the corresponding history.
node site/scripts/measure-search-cadence.mjs > target/queue.json
node site/scripts/measure-search-cadence.mjs --summarize target/queue.json
node --test --test-name-pattern 'moving (phone|tablet) search' site/scripts/test-inspection.mjs
```
