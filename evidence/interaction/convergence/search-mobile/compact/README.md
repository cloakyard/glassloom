# Search launch and opening in WKWebView

**All four launches showed a solid bar before glass.** In each movie the bar appeared over plain blue, remained light as the landscape loaded, then showed the landscape through the controls. Both initial launches had long gaps in the recording before the first glass frame. Only the two subsequent launches constrain the switch to within about 22 ms.

On December 28, 2026, Xcode 27.3 on macOS 27.3.1 recorded portrait XCTest taps on iOS and iPadOS 27.3 simulators. Each ran the [same packaged page](../README.md#compact-search-contrast-and-keyboard-return) from `Glassloom-Web-dev-abd460e5f2b9.zip`. Expansion ran first. Submission launched a fresh process on that simulator. Both movies produced exactly the [phone](phone.json) and [tablet](pad.json) reports from the earlier run.

All times below are **milliseconds from the first visible bar** in each launch. The last solid sample and first glass sample bracket the observed switch. The gap was 1,140 ms on the first phone launch and 1,350 ms on the first tablet launch. The recordings cannot establish the actual renderer delay within those intervals.

| Device and test | Last solid | First glass | Opening | Selected | Opening to selected |
| --- | ---: | ---: | ---: | ---: | ---: |
| iPhone 17 expansion | 213.3 | 1,353.3 | 2,388.3 | 2,868.3 | 480.0 |
| iPhone 17 submission | 105.0 | 126.7 | 1,210.0 | 1,676.7 | 466.7 |
| iPad A16 expansion | 211.7 | 1,561.7 | 2,730.0 | 3,048.3 | 318.3 |
| iPad A16 submission | 106.7 | 126.7 | 1,478.3 | 1,810.0 | 331.7 |

## Recheck the observations

The [phone strip](phone-startup.webp) and [tablet strip](pad-startup.webp) retain every decoded crop from the last blank sample through three consecutive selected samples, expansion first. Each 96 px row represents one recorded frame at one pixel per point. The strips preserve the decoded RGB losslessly after area downsampling. The original movies used H.264. The [phone timestamps](phone-startup.json) and [tablet timestamps](pad-startup.json) give each window’s zero-based movie start frame, zero-based row offsets within the window and presentation timestamps in 1/600 s ticks.

Run from the repository root with Python 3.11+, NumPy and Pillow. Recording also requires FFmpeg and ffprobe. To regenerate in a separate directory, copy the four original `phone` and `pad` JSON and WebP files into it, then pass that directory and `--record` followed by the two matching [capture directories](../../../../../scripts/check-webkit-search) made with `--record-video`.

```sh
python3 scripts/check-search-startup.py evidence/interaction/convergence/search-mobile/compact
```

The [check](../../../../../scripts/check-search-startup.py) verifies the crop digest and remeasures both windows. It uses two bright 6 × 6 px plate samples for the solid appearance. Glass and selected samples must have mean absolute RGB error below 3 on a 0–255 scale against the corresponding returned tabs and selected rows of the earlier screenshots. Opening is the first departure above 7 from the resting glass after the press highlight. Selected is the first of three consecutive matches. On both tablet launches a single earlier match occurred 183.3 ms before that sequence as the detached Search button moved past its final position.

The phone expands to a field and the tablet moves a circular Search button. The visual thresholds apply to these particular layouts and light appearance. They do not measure exact motion onset, spring settling, touch latency, SwiftUI parity or physical devices. Launch-to-opening times include XCTest waits.

For a separate view of the startup gap, the [page timing traces](timeline/README.md) record WebGL setup, animation callbacks, first draw and live controls on fresh simulator launches of the same ZIP.
