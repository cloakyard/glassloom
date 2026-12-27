# How repeatable are the first 40 ms of Search?

**The same tab edge appeared up to 8.3 ms apart across three recordings.** At 33.3 ms the right edge of the tab group differed by 36 pt. The first repeat captured an intermediate shape that the other two skipped. A model that forces the whole 74 pt jump into the original 8.3 ms sample interval would be fitting the recording cadence.

Both repeats used independent iPhone 17 simulators running iOS 27.3 (24C64), light appearance, portrait, 402 × 874 pt at 3×. The host ran macOS 27.3.1 with Xcode 27.3 (27C47). The [SwiftUI fixture](../../../../../reference/search-tabs/SearchTabs.swift) and [XCTest](../../../../../reference/search-tabs/SearchTabsTests.swift) were unchanged. Each test tapped Search from Listen, tapped the field, then tapped Close. Both tests passed and their settled accessibility bounds matched the [original](../phone.json).

## Observations

Positions are points from the left screen edge. Times are relative to each recording's last frame before the visible right edge of the tab group fell below x = 300. This anchor precedes the measured contraction and follows the initial growth on touch. The movies do not record a touch timestamp.

| Observation | [Original](../expansion.csv) | [Repeat 1](1/expansion.csv) | [Repeat 2](2/expansion.csv) |
| --- | ---: | ---: | ---: |
| Last frame with the tab group at x = 310.67 | 0 ms | 0 ms | 0 ms |
| First frame at x = 278.33 | 25.0 ms | 20.0 ms | 25.0 ms |
| Right edge of tab group at 33.3 ms | 204.33 | 240.33 | 204.33 |
| Left edge of Search at 33.3 ms | 206.33 | 242.00 | 206.67 |
| Right edge of Search at 33.3 ms | 355.67 | 367.33 | 355.00 |
| First frame with tab group at x = 204.33 | 33.3 ms | 41.7 ms | 33.3 ms |
| First frame with Search right edge at its minimum x = 328 | 101.7 ms | 98.3 ms | 96.7 ms |

The first observation below x = 300 follows an unsampled interval of 20 to 25 ms. The tab group crossed x = 220 between 25.000 and 33.333 ms in the original and second repeat, and between 33.333 and 41.666 ms in the first repeat. Subtracting the original timestamps before rounding gives the 8.3 ms spread. Repeat 2 has the only sample exactly at 40 ms. Its inner edges repeat the 33.3 ms positions. No interpolated positions or time scaling enter the comparison.

This spread describes these three recordings only. Display sampling, duplicated frames, encoder skips and concurrent host load can all affect timing. Neither physical touch latency nor a unique velocity curve follows from these samples. A useful regression check compares the order and position of the shared shapes and the time ranges in which they appear.

## Reproduce

Follow the [original setup](../README.md#reproduce). The [repeat checker](../../../../../scripts/check-search-repeats.py) reuses the original 19-line grayscale scan, threshold, bounds checks and presentation timestamps. Blank inner edges indicate a joined silhouette. The two new sets retain [scan lines](1/phone-strips.png) and [times](1/times.json) for the first repeat and [scan lines](2/phone-strips.png) and [times](2/times.json) for the second. Run this check without a simulator.

```sh
python3 scripts/check-search-repeats.py
```

For the recorded movies, the zero-based sample windows start at frames 317 and 342. Time zero is frame 335 at 21.201667 s and frame 360 at 22.701667 s respectively. The [first](1/movie.json) and [second](2/movie.json) manifests give the H.264 movie hashes. Raw movies and XCTest bundles stay under `target/release03` outside version control.

```sh
python3 scripts/check-search-repeats.py \
  --capture target/release03/search-1 317 \
  --capture target/release03/search-2 342
```

Use `scripts/capture-search-tabs iPhone-17 NEW_FOLDER` twice for new recordings. Locate the first contraction below x = 300 in each recording and subtract 19 from its zero-based frame index to center the same 56-frame window. The extraction command replaces both repeat samples and retains the original grader's checks for settled geometry, peak and minimum. A different peak or minimum requires review of the raw movie.
