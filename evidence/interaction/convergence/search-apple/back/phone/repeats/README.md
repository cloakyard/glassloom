# Independent Search and Back contacts on iPhone 17

Two fresh iOS 27.3 simulators repeated the [SwiftUI sequence](../../README.md) after the Web pressure response had been set. Each run launched the app three times in portrait with light appearance. XCTest tapped Search, then tapped Listen twice and held it for 300 ms on the third launch. Each return restored Listen without opening the keyboard. The host used macOS 27.3.1 on Apple silicon and Xcode 27.3 (27C47).

## Back lift

On [77 new samples](trace.csv), the mean absolute radius error fell from **2.529 to 0.390 CSS px** between [the earlier Web package](before.json) and [the 0.3 preview](current.json). The preview `glassloom-0e13aa3f48e8caa2` reproduced every per-contact result from `glassloom-ba4d20d544de8c85`, the pressure profile frozen before these recordings. The largest remaining error occurred at the end of a tap. The Web button was still rising when the visible SwiftUI rim had already receded by 1.33 pt.

| Contact | Samples | Earlier mean | Preview mean | Preview maximum |
| --- | ---: | ---: | ---: | ---: |
| Four taps | 32 | 3.092 | 0.717 | 2.188 |
| Two holds | 45 | 2.129 | 0.158 | 0.946 |

For all four taps, the native radius peaked at 30.00–30.33 pt about 15–17 ms before zero and ended at 28.67–29.00 pt. The Web radius at zero was 30.65–31.05 px. Both holds peaked at 32.67 pt and ended at 32.00 pt, against 31.94 px on the Web. The first tap averaged 0.889 px error, above the 0.8 px per-contact limit used for the [original calibration](../../../../../../../site/scripts/test-search-pressure.mjs). These independent measurements do not change that limit.

The scan tracks the upper rim at x 52 pt, y 822 pt. Zero is the final frame before the leading edge of the returning row extends past x 90 pt on its right. The next video frame arrives 23.3–28.3 ms later. The browser replay starts at the last sample within 0.2 pt of a 24 pt radius and retains all intervening frames through zero. These intervals were 90.0–96.7 ms for taps and 330.0–331.7 ms for holds. They include timing uncertainty from video sampling and the visible response. XCTest does not supply exact touch timestamps in the movie.

## Initial Search lift

All [six Search taps](search.csv) showed a second rise before expansion. The visible upper extent grew to 39.33–39.67 pt, dipped to 35.33–36.67 pt and returned to 36.67–38.67 pt at zero. First peaks occurred 86.7–113.3 ms before zero. The low point after the peak occurred 5–30 ms before zero.

For Search, the scan follows the upper rim at x 350 pt and uses both outer edges to locate the start of the morph. The inside edges can merge. At zero the right edge still reaches x 383 pt or farther and the leading rail starts between x 20 and 22 pt. In the following frame the right edge has moved to x 381 pt or less and the rail starts at or beyond x 22 pt. The trace retains up to 300 ms preceding zero. One take begins after the button has already lifted. There is no inferred touch-down or Web error score for Search.

## Reproduction

The [native verifier](../../../../../../../scripts/check-search-back-pressure.py) checks the two movie hashes for reuse, reads the [first](1/frames.json) and [second](2/frames.json) sets of frame indices and 600 Hz presentation timestamps, and rebuilds both CSVs. Each capture retains the median vertical profiles across 20 physical pixels at 3× and the two 19-row strips bracketing each transition. The scan uses the same grayscale threshold and five-pixel run as the original Back measurement.

The [Web replay](../../../../../../../site/scripts/measure-back-pressure.mjs) uses Playwright at 402 × 874 CSS px, synthetic Back contacts and a controlled clock with the opaque renderer. Each CSS px corresponds to one native point. Chromium 161.0.8219.4 supplies the left-to-right values. Firefox 162.0.1, WebKit 27.2 and the mirrored runs agreed within 0.02 px at each timestamp. Each native sample contributes once to the mean, including repeated positions. The replay measures DOM geometry. Physical input, optical borders, display latency and the release trajectory require separate checks.

Run from the repository root with the [capture prerequisites](../../../README.md#reproduce), Python, NumPy, Pillow and the site’s Playwright browsers. Set the package path to an extracted 0.3 preview.

```sh
python3 scripts/check-search-back-pressure.py
GLASSLOOM_WEB_PACKAGE=/path/to/glassloom-web node site/scripts/measure-back-pressure.mjs
```

To collect another pair, use fresh output paths.

```sh
scripts/capture-search-tabs iPhone-17 target/back-one back
scripts/capture-search-tabs iPhone-17 target/back-two back
python3 scripts/check-search-back-pressure.py --directory target/new-pressure \
  --capture target/back-one target/back-two
GLASSLOOM_WEB_PACKAGE=/path/to/glassloom-web node site/scripts/measure-back-pressure.mjs target/new-pressure/trace.csv
```
