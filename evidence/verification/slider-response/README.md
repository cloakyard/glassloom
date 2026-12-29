# Continuous slider release

The [ordered replay](response.json) follows 144 SwiftUI thumb drags from the iPhone 17 and iPad (A16) simulators running iOS and iPadOS 27.3. XCTest dragged the thumb forward and back on a 252 pt rail in portrait, Light and Dark. Each group of four starts at 25%. Subsequent presses must hit the model's own last landing. All 144 grips succeeded, both editing probes agreed on every stroke and the largest landing error was below 0.000008 pt.

**Eight of nine recordings passed the existing limits.** The four main recordings now pass together with mean absolute error 0.264 pt at the first poll at or after 100 ms. The earlier iPhone Dark outlier fell from 2.331 to 2.098 pt, just inside the 2.1 pt limit. SwiftUI showed no movement at that poll. All 32 slow strokes in the [separate cadence study](../../macos/inspection/cadence/README.md) moved after lift, including a similar grouped dispatch. We retained the return motion.

## Response choice

The [Rust tracker](../../../crates/glassloom/src/slider_control/momentum.rs) and [Web delivered profile](../../../ports/web/slider.mjs) now retain 90% of release speed on a slow return. The threshold uses unscaled speed. Fast throws share the 350 ms smooth response. The 450 ms edit deadline and projected destination stay fixed. Web callers can set an explicit response or a different duration. For a custom duration the default fast response is still 80% of the duration. Smoothed input keeps its own tuning.

Mean absolute errors in points compare the old full-speed return and fast period of each host with the shared defaults. The fast comparison changes only the response period in the same Rust probe. Timings for setter and display-link observations start at the delivered up event. The early probes keep their recorded elapsed times. Speeds are XCTest requests.

| Input | Observation | Count | Previous | Shared |
| --- | --- | ---: | ---: | ---: |
| 120 pt/s | Early probe | 72 | 0.154 | 0.084 |
| 120 pt/s | Setter | 687 | 0.180 | 0.083 |
| 120 pt/s | Display callback | 1,102 | 0.132 | 0.108 |
| 320 pt/s | Early probe | 72 | 0.674 | 0.497 |
| 320 pt/s | Setter | 803 | 0.388 | 0.292 |
| 320 pt/s | Display callback | 1,086 | 0.289 | 0.373 |

The 350 ms period improved early mean error over 360 ms in each recording and tracked the setter more closely. It increased display callback error. On the first iPad Light quick return in cadence trial 1, a poll at +293 ms still read the +46 ms write. The error grew from 13.852 to 13.925 pt. This recording still exceeds both the 2.1 pt maximum and the 0.8 pt mean limit (1.034 pt). Separately, 72 of 3,153 move readings differed from the previous delivered position by more than 0.001 pt, all at first pickup. These are binding comparisons. Display latency, physical finger feel and rendered alignment remain unverified.

## What each callback could read

In the four cadence trials on build 24C64, every post-lift display callback (2,188) and poll (128) agreed with the last recorded setter on value and editing state. The [response report](response.json) preserves the original limits and adds a diagnostic under `heldWrite`. This samples Rust at the latest SwiftUI setter available to each read, using the lift value before the first release setter.

| Callback error in points | Mean at read | Mean at last setter | Peak at read | Peak at last setter |
| --- | ---: | ---: | ---: | ---: |
| 120 pt/s | 0.108 | 0.094 | 1.594 | 1.000 |
| 320 pt/s | 0.373 | 0.263 | 13.874 | 1.291 |

The iPad Light callback at +287.497 ms and poll at +293.425 ms both held the +45.793 ms write. The next setter arrived at +313.494 ms. The error at that held write was 0.714 pt. These times start at delivered lift. The original early probe starts 0.331 ms later, so its 13.925 pt error differs slightly from the 13.928 pt in `worstReadsFromUp`. The elapsed-time failure stays open. The shared spring and deadline are unchanged.

## Browser checks

December 29, 2026 on macOS 27.3.1 ARM64 with Rust 1.101.0 and Node 26.15.1. The [cross-runtime probe](projection.json) sent synthetic touch events to mounted ranges in headless Chromium 161, Firefox 162 and WebKit 27.2. At all six times on each of 40 strokes, default Web and Rust values agreed within 0.001 pt and editing states matched. An explicit 360 ms override changed the intermediate value while preserving the landing. A custom 300 ms deadline matched an explicit 240 ms response.

The [recorded browser replay](../../interaction/apple-27/sliders/README.md) passed 32 of 32 delivered landings per engine. With delivered pickup the mean absolute release error fell from 0.154 to 0.125 pt. Mean lift error remained 0.500 pt and mean rest error stayed below 0.000002 pt.

### Slow pickup on wide screens

In trial 3 on iPad Dark a 12.5 pt displacement was followed by another 4.5 pt after 33.155 ms. With independent events, Web absorbed that second movement into the grip. All four consecutive drags diverged from Rust. Across each engine the peak difference reached 30 pt during release, 13.694 pt at rest and 111 samples disagreed on editing state. The recorded coalesced packets already passed.

The delivered profile now uses Rust's 25 ms window for that next independent move. The [mounted browser test](cadence-web.json) replayed all 64 strokes with and without packet history, using the recorded input and arrival times. At 3,870 distinct observations per mode per engine, the maximum difference from Rust was below 0.000007 pt. Editing matched throughout. All 72 boundary cases per engine passed, including movement of half a point over 250 ms in both directions, delayed event delivery, automatic pickup and an explicit 10 pt threshold. The test uses synthetic pointer events and a virtual animation clock. Physical latency and compositor timing remain unmeasured.

### Fast reversal and a second grip

On wide screens, delivered pickup could keep absorbing movement after the finger reversed, paused or lifted. A jump from 10.5 to 21.5 pt followed by movement to 24 pt left the Web value 4.5 pt behind Rust at lift. It also suppressed the 48 pt throw. The revised slider fixes the origin after one nearby outward move. A duplicate sample with the same timestamp and position leaves that opportunity intact.

| Synthetic test per browser | Before | Revised |
| --- | ---: | ---: |
| Compact threshold strokes matching Rust | 20/20 | 20/20 |
| Wide delivered strokes matching Rust | 2/14 | 14/14 |
| Maximum landing difference | 52.5 pt | <0.001 pt |
| Second grips catching a moving release and completing correctly | 0/18 | 18/18 |

The second-grip checks depend on the fast throw above. The earlier slider never launched it. At 50, 100 or 449 ms, the test presses the moving thumb, reverses during the new pickup and invokes a queued callback from the first drag. The new preview must survive. Releasing commits once, while cancellation and lost capture restore the value at the second press. Both directions passed. The first flight uses Rust as the reference. The subsequent interruption checks exercise browser ownership only. These cases do not establish SwiftUI behavior on physical hardware.

### Delayed delivery after a fast drag

The [delayed input probe](../../../scripts/check-slider-projection.mjs) withholds the last one or two moves until 600 ms after lift. It preserves the input timestamps. Thirteen paths run in both reading directions, including a reversal after crossing zero and a return to the original grip. Each row covers 52 cases per browser.

| Late input option | Reference | Passed before | Passed after |
| --- | --- | ---: | ---: |
| Precise seek, the default | Rust lift value | 52 | 52 |
| Settle | Rust landing value | 20 | 52 |
| Settle with 3 px maximum travel | Live Web landing with that limit | 0 | 52 |
| Settle with 5 ms projection | Live Web landing with that projection | 8 | 52 |

The earlier recovery path capped the throw from the previous position. In the largest mismatch the binding moved from 151 to 89 pt, then settled at 103 pt after a stall. Live Web and Rust continued to 41 pt. Returning to the initial 63 pt grip could also commit an unintended seek to 45 pt.

[Live and delayed releases](../../../ports/web/slider.mjs) now subtract the final binding movement before limiting the remaining throw. Delayed tracking keeps one numeric position instead of allocating an extra object per stall. In all three browsers, all 208 cases finished within 0.001 pt of the expected value. Settling skipped stale previews and animation. Returning to the grip produced the return callback without a commit. The stall is synthetic and does not resolve the iPad callback discrepancy above.

### Mobile WebKit

[Two runs on iPhone and iPad simulators](webkit/README.md) compared 348 binding changes and 16 landings with Rust. Each device also passed the same delayed delivery and interruption cases on an isolated clock.

## Repeat

Run from the repository root with Python 3.10+, Rust and the site's Playwright browsers installed. The response report retains failures as data. The separate 64-stroke check enforces the original limits.

```sh
study=$(mktemp -d)
python3 scripts/compare-slider-response.py --plan "$study/plan.json"
python3 -m unittest scripts.test_slider_cadence
node scripts/check-slider-cadence.mjs "$study/plan.json"
python3 scripts/compare-slider-scrubbing.py --check
node scripts/check-slider-projection.mjs
for engine in chromium firefox webkit; do
  node site/scripts/replay-control-input.mjs evidence/interaction/apple-27/sliders "$engine" --delivered-landings
done
```

To reproduce the independent pickup failure, extract `ports/web` from `3944a6f65` and pass that directory as the second argument to the cadence check. The check prints the results before failing.

To reproduce the 128 delayed delivery failures per browser, run the current projection check against the earlier module.

```sh
git archive 6271bdbb7 ports/web | tar -x -C "$study"
node scripts/check-slider-projection.mjs "$study/ports/web"
```

To reproduce the wide reversal and second-grip failures, use the current script with the previous Web module. This command prints the comparison and exits with a failed assertion.

```sh
git archive 579f9edab ports/web | tar -x -C "$study"
node scripts/check-slider-projection.mjs "$study/ports/web"
```

To repeat both baseline measurements, use a disposable source copy. The first command after extraction measures the old return. The second measurement changes its fast period to the former Web value.

```sh
old=$(mktemp -d)
git archive c9c957204 scripts/compare-slider-scrubbing.rs crates/glassloom/src/slider_control crates/glassloom/src/spring.rs | tar -x -C "$old"
python3 scripts/compare-slider-response.py --probe "$old/scripts/compare-slider-scrubbing.rs"
sed 's/GlassSpring::SMOOTH_RESPONSE/Duration::from_millis(360)/' "$old/crates/glassloom/src/slider_control/momentum.rs" > "$old/fast.rs"
mv "$old/fast.rs" "$old/crates/glassloom/src/slider_control/momentum.rs"
python3 scripts/compare-slider-response.py --probe "$old/scripts/compare-slider-scrubbing.rs"
```
