# The frame between previews

Both short Web taps still had **one changed frame after 550 ms** in the [new recording](results.json). The two 300 ms holds and all four SwiftUI contacts passed. The adjacent titles had stopped changing by the usual 580 ms preview. Saving the actual late frames reveals where they still changed.

![A late Web tap, its settled rail and the changed pixels in white for both launch orders](late.png)

The first row is Web first and the second SwiftUI first. Each row shows the actual missed frame, its final reference and an absolute difference mask above 15 grayscale levels. These 350 × 60 crops begin at (230, 24) pt. The first 124 columns cover the first slot. Points outside that slot include other titles and the magnifier.

| Web tap | Frame after lift | Changed pixels | Outside first slot | Changed at the 580 ms preview | Outside slot then |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Web first](taps.png) | 552.4 ms | 227 | 102 | 18 | 0 |
| [SwiftUI first](repeat.png) | 550.7 ms | 233 | 104 | 23 | 0 |

Both misses were in frame 38 counting from zero. Differences spanned x 283–479 and y 37–70 pt. The [normal check](../README.md#what-reached-the-screen) fails when more than 105 pixels differ after the deadline. The margin in time is smaller than the uncertainty of the simulator display clock. We kept both failures. The earlier label change reduced persistent resampling, and the [new texture cache](../../../ink/README.md) reduces allocation. Neither provides a guarantee about which frame reaches the display. Trace the last change of texture size alongside the displayed outline before shortening the spring.

## Timing in milliseconds

On December 28, 2026 we repeated the [same synthetic contacts](../README.md#what-reached-the-screen) in Xcode 27.3 on macOS 27.3.1. SwiftUI and WKWebView with WebGL 2 ran on the iPad A16 simulator in iPadOS 27.3, light appearance, portrait at 2×. Each pair lists Web first and SwiftUI first. The display clock and other tests shared the host. The results cannot establish hardware latency.

| Contact | First change from press | Button gone after lift | Settled after lift |
| --- | ---: | ---: | ---: |
| SwiftUI tap | 33.3 / 16.0 | 14.2 / 12.5 | 535.9 / 517.5 |
| Web tap | 37.3 / 40.2 | 54.1 / 52.4 | 569.1 / 567.4 |
| SwiftUI hold | 15.5 / 15.3 | 25.1 / 17.5 | 370.1 / 374.2 |
| Web hold | 40.3 / 29.3 | 55.2 / 52.2 | 418.5 / 417.2 |

The gap stayed empty across 447 Web and 659 SwiftUI frames. In all four Web cases the first change and dismissal each matched the page marker. To repeat, [capture the pair](../README.md#repeat-the-comparison). Run the checker with `--taps --record-late` for a diagnostic report. It prints every failed take, records the time from lift, frame index, changed pixel count, count outside Guide, and display bounds as x, y, width, height in `lateChanges`. Each zero-based `strip` indexes a row of `late.png`. The diagnostic requires a long stable tail. Use the default `--taps` check without the diagnostic option for a passing run.
