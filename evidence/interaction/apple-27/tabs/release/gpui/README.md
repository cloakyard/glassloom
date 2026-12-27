# GPUI tab tracking and release

We replayed the delivered contacts from SwiftUI on iPhone 17 and iPad
(A16) simulators running iOS and iPadOS 27.3 (24C64). XCTest drove ten
sweeps per appearance, in light and dark, at standard motion. The Rust
controller received the measured tab rectangles, with one sample per
event and the host accepting selection at lift.

The table compares the **analytical center** of the Rust selection with
the horizontal rim center measured in each matched SwiftUI movie frame.
Errors are absolute differences in points. The first revision already
samples the grip at lift even when no paint occurred. The second lets
finger speed contribute to tracking and finishes the remaining trail
with the follower's velocity. Its contribution fades on a stationary hold.

| Input | Pairs / requested | Mean, 0c8b6e91 → 0862403d | p95, same order |
| --- | ---: | ---: | ---: |
| iPhone drag | 733 / 813 | 4.558 → 4.167 | 9.792 → 7.964 |
| iPhone release | 153 / 180 | 6.410 → 4.530 | 11.454 → 9.543 |
| iPad drag | 736 / 776 | 6.056 → 5.242 | 15.156 → 14.376 |
| iPad release | 154 / 180 | 8.311 → 6.169 | 12.048 → 10.382 |

At 520 pt/s, mean release error fell from 6.200 to 2.585 pt on iPhone
and 6.984 to 3.181 pt on iPad. The slow sweeps with a pause before lift
were unchanged. We used earlier captures to check the response before
scoring this set. The result leaves GPUI pixel output, display timing,
physical touch and reversals from an unselected tab unverified.

## Measurement limits

We kept the original WebKit comparison's paired observations, through
Web build `glassloom-09ec16934237e7e4`. Motion requires a unique delivered
position within one device pixel. Release uses the first nine requested
stamps. Both Web lenses and a native rim fit must be available. One fit
is visibly wrong. In iPad light gesture 16, stamp 8 at 189.879 ms after
lift, the movie shows the selection around Pins near x = 508. The reader
reported x = 330.5. This pair remains in both means and accounts for
about 1.15 pt of each iPad release mean.

## Reproduce

From a prepared development checkout with the two Git revisions, Cargo,
rustc and Python 3.10 or newer, run the following command.

```sh
python3 evidence/interaction/apple-27/tabs/release/gpui/audit.py
```

The [audit](audit.py) finds the GPUI library via Cargo, extracts the
private Rust controller and springs from each commit and compiles a
[windowless probe](probe.rs). [Samples](samples.json) store absolute
tab rectangles in points and contacts as delivered nanoseconds from the
gesture origin, x coordinate and measured center. A null center still
drives motion. Release rows contain time and measured center. The p95
uses nearest rank.

To recheck the original movies, append `--verify-movies CAPTURES CHECKED`.
The first directory holds the `iPhone` and `iPad` recording folders.
The second holds `earlier/` and `current/` with each device's
`{device}-webkit-normal.json` and `report/{device}-landings.json`.
The optional check needs NumPy, Pillow and FFmpeg. It uses the original
[frame reader](../../../../../../scripts/measure-tab-drag.py) and verifies
the paired scores and every stored input and observation.
