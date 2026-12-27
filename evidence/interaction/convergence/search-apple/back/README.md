# Returning to Listen before editing

In SwiftUI on an iPhone 17 running iOS 27.3, the compact Listen symbol grows under the finger before the tab row returns. The Search field shortens from its **left edge**. Its right edge moves outward by just seven points. Holding Listen for 300 ms produces a larger initial lift and a wider returning row.

The [SwiftUI app](../../../../../reference/search-tabs/SearchTabs.swift) and [XCTest](../../../../../reference/search-tabs/SearchBackTests.swift) ran in portrait, light appearance on disposable simulators with Xcode 27.3 (27C47) and macOS 27.3.1. Each device received two synthetic taps and one 300 ms press on Listen after selecting Search. All six returns restored Listen, with no field or keyboard at the end. The test checked keyboard absence before and after each return.

## iPhone 17

The [comparison](phone/comparison.png) shows the taps in the first two columns and the press in the third. The [trace](phone/trace.csv) uses points from the top left on a 402 × 874 pt screen at 3×. XCTest tapped the symbol at (52, 822), 36 pt left of the field. The accessibility tree exposed no separate Back button.

| Measurement | First tap | Second tap | 300 ms press |
| --- | ---: | ---: | ---: |
| Largest visible radius before the row expands | 30.33 pt | 30.00 pt | 32.67 pt |
| Radius at zero | 29.00 pt | 28.67 pt | 32.00 pt |
| Leftmost x of the row | 15.67 pt | 16.33 pt | 10.67 pt |
| Time of that minimum | 76.7 ms | 75.0 ms | 46.7 ms |
| Search left edge passes halfway | ≈61 ms | ≈63 ms | obscured |
| Search left edge reaches x 323 | 236.7 ms | 240.0 ms | 230.0 ms |

Zero is the last frame before the leading section’s right edge passes x 90. During the press, the radius rises from 24 to 32.67 pt and settles near 32 pt before the row expands. The two inner rims merge in the scan from 28.3 through 78.3 ms, so the trace leaves those values blank. Both taps show the Search left edge at x 120.67 by 26.7 ms, x 193 at 53–57 ms and x 225 at 75–77 ms. Linear interpolation estimates when it crosses x 203.5, halfway from x 88 to x 319. All three takes overshoot by about four points before settling.

Each phone take starts with the first Search tap in a new app process. A preliminary second selection in one process brought up the keyboard. Repeated selection needs its own measurement. [Close from editing](../close/README.md) follows a different path above the keyboard.

## iPad A16

On iPadOS 27.3 at 820 × 1180 pt and 2×, the central tab row remains visible. XCTest selected Search, then tapped or pressed Listen near (304, 54) in the same process. In the [comparison](pad/comparison.png), the selection starts moving toward Listen while the separate trailing Search button is still present. For the hold, the selection already covers Listen when that button disappears.

Here zero is the last frame with the separate Search button. The [trace](pad/trace.csv) measures mean grayscale inside it at x 773–803 and y 39–69 pt. The signal falls from about 144 to 73 between successive samples, separated by 10.0, 11.7 and 13.3 ms. These gaps bound the observed change. They do not measure touch latency.

### The moving selection lens

**The center arrives before the lens finishes stretching.** In both taps the lens reaches Listen near x 304 by 67 ms. It keeps growing to 113–114 pt wide, compresses to 67 pt and recovers to about 81 pt. The [measurements](pad/lens.csv) retain the two visible edges independently. The table gives horizontal center and width in points, measured from the same button disappearance as above.

| Elapsed | First tap, x / width | Second tap, x / width |
| --- | ---: | ---: |
| Before contact | 531.5 / 49 | 531.5 / 49 |
| 0 ms | 397 / 72 | 386.5 / 75 |
| 28.3 ms | 338 / 88 | 332 / 90 |
| 66.7 ms | 304 / 106 | 302.5 / 107 |
| 118.3 ms | 300 / 114 | 299.5 / 113 |
| 201.7 ms | 297.5 / 95 | 298 / 94 |
| 353.3 ms | 297.5 / 67 | 297.5 / 67 |
| First frame at or after 650 ms | 304.5 / 81 | 304.5 / 81 |

During the 300 ms press the lens reaches x 304.5 and a width of 115 pt **116.7 ms before zero**. At zero it is already moving past Listen, centered at x 296 with a width of 100 pt. The remaining travel includes a center near x 293.5 and a return to x 304. Measuring the motion only after button disappearance would miss most of the press.

The grader checks the dark border above and below the lettering, sampling y 38–46 and 61–69 pt across x 230–580 pt. For each side it compares grayscale one point outside the candidate edge with the edge itself along circular arcs of radius 17–28 pt and a straight edge. It clips each difference to ±24, requires a mean of at least 12 and rejects a competing edge over 6 pt away if its score is within two levels. It reports the midpoint and width only when both edges resolve.

The [additional frames](pad/lens-tail.png) and [timestamps](pad/lens-tail.json) continue each take immediately after the original 430 ms window through the first sample at or after 650 ms. Both edges resolved in 141 of 163 frames. Some borders blend into the rail, especially near 270–310 ms in the taps. Blank entries remain unmeasured. Repeating the scan at 2× on the source movies gave 138 samples measurable at both scales, with differences up to 1 pt in center and 2 pt in width. This tests sensitivity to downsampling. Optical edges may differ from the underlying layout.

## Read and reproduce the captures

Both comparison sheets show the first retained frame, the sample nearest −40 ms, zero, the next frame, then samples nearest 50, 90, 120, 180, 235 and 400 ms. The [phone](phone/controls.png) and [tablet](pad/controls.png) strips preserve all 120 samples per device at one pixel per point. The [phone metadata](phone/frames.json) and [tablet metadata](pad/frames.json) give each movie’s SHA-256, zero-based source frames and presentation timestamps in units of 1/600 second. Idle periods can span many milliseconds between frames.

The phone grader reuses the [expansion](../README.md) scan across 19 center rows at full horizontal resolution. It takes the 80th percentile in each column and keeps spans above 118 gray levels at least seven pixels wide. For the upper extent it measures from y 822 to the first five consecutive pixels above 118 in the median profile across x 48⅔–55⅓ pt. This approximates the button radius while the symbol is centered. Once the row grows, it describes the surface height at that location.

Run the first command with Python, NumPy and Pillow to verify the retained samples. To repeat the XCTest with the [capture prerequisites](../README.md#reproduce), run the remaining commands in a checkout with fresh output paths.

```sh
python3 scripts/check-search-back.py
scripts/capture-search-tabs iPhone-17 target/back-phone back
scripts/capture-search-tabs iPad-A16 target/back-pad back
python3 scripts/check-search-back.py --directory target/back-comparison \
  --capture target/back-phone target/back-pad
```

These videos do not reveal exact touch-down or release times. The marks describe visible glass on this background, independent of touch target size. Real fingers, interruption, drag, reduced motion, other orientations and cross-platform parity remain unverified.
