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

## Browser checks

December 29, 2026 on macOS 27.3.1 ARM64 with Rust 1.101.0 and Node 26.15.1. The [cross-runtime probe](projection.json) sent synthetic touch events to mounted ranges in headless Chromium 161, Firefox 162 and WebKit 27.2. At all six times on each of 15 strokes, default Web and Rust values agreed within 0.001 pt and editing states matched. The [previous maximum](../slider-projection/README.md) was 0.510 pt. An explicit 360 ms override changed the intermediate value while preserving the landing. A custom 300 ms deadline matched an explicit 240 ms response.

The [recorded browser replay](../../interaction/apple-27/sliders/README.md) passed 32 of 32 delivered landings per engine. With delivered pickup the mean absolute release error fell from 0.154 to 0.125 pt. Mean lift error remained 0.500 pt and mean rest error stayed below 0.000002 pt.

## Repeat

Run from the repository root with Python 3.10+, Rust and the site's Playwright browsers installed. The response report retains failures as data. The separate 64-stroke check enforces the original limits.

```sh
python3 scripts/compare-slider-response.py
python3 scripts/compare-slider-scrubbing.py --check
node scripts/check-slider-projection.mjs
for engine in chromium firefox webkit; do
  node site/scripts/replay-control-input.mjs evidence/interaction/apple-27/sliders "$engine" --delivered-landings
done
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
