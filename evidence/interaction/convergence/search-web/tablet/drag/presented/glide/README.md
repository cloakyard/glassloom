# Tab return with fewer keyframes

On December 28, 2026, we replayed four Search turns in SwiftUI and four in WKWebView on one iPad A16 simulator running iPadOS 27.3. Xcode 27.3 ran the synthetic touches on macOS 27.3.1, portrait at 820 × 1180 pt and 2× in light appearance. The [current package](results.json) was `glassloom-2c622574bd9284a8`, with [fewer keyframes](../../../../../../../performance/web-lift/glide/README.md). The [previous comparison](../press/after/results.json) used `glassloom-84ed4bbe65a7583e`.

All eight turns passed the [same display, clock and selection checks](../README.md#measurement) on the first run. Across 490 Web and 773 native frames the separate Search button never crossed the gap. The four live WebGL 2 turns preserved the selected tab until lift, then committed Route. SwiftUI selected Saved in the same middle slot. Neither app opened the keyboard.

## Display timing

Medians in milliseconds across four turns. The first two columns start at receipt of the press. The last two start at receipt of lift.

| App | First change | Broad rail change | Search button gone | Rail settled |
| --- | ---: | ---: | ---: | ---: |
| Previous SwiftUI | 11.50 | 40.65 | 15.15 | 391.05 |
| Current SwiftUI | 9.70 | 38.00 | 14.45 | 390.45 |
| Previous WKWebView | 35.15 | 58.85 | 45.70 | 432.65 |
| Current WKWebView | 30.50 | 46.65 | 51.90 | 432.75 |

Web first response improved on three turns. In the fast turn with a 100 ms pause, it rose from 33.0 to 36.7 ms. In the slow turn with a 100 ms pause, the broad change came 25.4 ms earlier but the button disappeared 18.4 ms later. The fast turn with a 200 ms pause took longest to dismiss the button and settle, at 53.8 and 450.4 ms.

The first rail change matched the page marker's first frame in all four Web turns. The button disappeared on the frame the marker cleared. Across the eight recordings the largest 90th percentile clock residual was 9.7 ms, with a single-frame peak of 22.3 ms. The diagnostic clock now clears its strip between touches. Each turn still launched a fresh process. The small set, different packages and simulator scheduling leave the cause of the timing differences open. These observations do not establish physical device latency.

## Visible rim

Compare the [original pauses](turns.png) and [exchanged pauses](turnsDwell.png). SwiftUI is on the left, WKWebView on the right. The first ten rows show the slow turn and the last ten the fast turn. The final row of each turn is the nearest sample to 235 ms after press. Actual times are in `previewMs`.

The held Web lens has dark horizontal bands just inside the bright top and bottom edges. They also appear in the previous build. To inspect them, average each grayscale row across x 295–314 pt and take the largest absolute change between adjacent row means separately for y 34–39 and y 68–73 pt. Across the eight regions in the four final rows the jumps were 124–148 levels on Web and 5.8–78 on SwiftUI. This is a local diagnostic. The two backgrounds and labels differ, and the crop does not track the moving edge.

[Repeat the paired capture](../README.md#reproduce) with the extracted ZIP. We ran the checker twice, with and without `--press`. All measurements agreed. Only the preview timestamps and frame choices differed. This directory keeps the press report and both press strips.
