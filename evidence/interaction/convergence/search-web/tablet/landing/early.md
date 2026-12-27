# Why the early center difference reaches 53 pt

In [the second SwiftUI tap](../../../search-apple/back/pad/lens.csv), frame 576 places the lens at x 428 with width 64. The [WebGPU replay](hardware.json) of `glassloom-0e13aa3f48e8caa2` puts it at x 481.06 with width 57.74. The replay aligns pointer down with the first changed lettering. Both samples fall 30 ms later. **The bar stayed centered.** In frames 575–576 its sides move from 260–560 to 258–562 pt. Translation of the bar cannot account for the difference.

## Tap timing

The [XCTest](../../../../../../reference/search-tabs/SearchBackTests.swift) tapped Listen at (303.8, 54) on the iPad A16 simulator running iPadOS 27.3. The simulator diagnostics and [movie timestamps](../../../search-apple/back/pad/frames.json) measure different stages.

| Interval in ms | Tap 1 | Tap 2 |
| --- | ---: | ---: |
| Requested by XCTest | 50 | 50 |
| BackBoard contact present | 70.7 | 68.3 |
| Two UIKit touch sends to the app window | 80.0 | 83.0 |
| First changed lettering to last detached button | 66.7 | 63.3 |

The two initial UIKit sends were 5146.928 ms apart. The first changed movie frames were 5153.333 ms apart. The second visual start therefore falls about 6.4 ms later relative to its UIKit send. The movie and the diagnostics have no shared absolute origin. A requested tap duration cannot identify a presentation time.

## Sensitivity to the start time

A separate Chromium WebGPU replay sampled the held touch every 2 ms. An extra sample at 36.405 ms, using that relative shift, puts the Web lens at x 458.11. The difference falls to 30.11 pt. The 44 and 46 ms draws give x 433.31 and 427.28 with widths 68.65 and 70.11. Linear interpolation puts x 428 at 45.8 ms with width 69.9, about 6 pt wider than SwiftUI.

In the movie the center moves from x 475.5 to 428 in 6.7 ms. Two later frames 15 ms apart both show x 386.5. Tap 1 repeats x 441.5 for 13.3 ms. A single timing correction cannot reconstruct motion between captures. The original check retains the 53.06 pt maximum. A synchronized input and presentation trace would help separate curve error from capture cadence before changing the spring.

To repeat the checks on a fresh capture, compare the synthesized touch offsets in XCTest diagnostics with contact changes in BackBoard and the paired UIKit window dispatches for SearchTabs. For the bar bounds, average rows 24–35 of each 60-row [strip](../../../search-apple/back/pad/controls.png). In its first 350 columns take the outer span above 106 gray levels and add 230 pt. These numbers describe two synthetic taps and a controlled animation clock. They cannot establish physical touch latency.
