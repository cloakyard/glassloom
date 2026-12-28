# Returning tablet labels to their resting resolution

After a quick tap in Search, the other two titles used to change as the selected tab finished contracting. In the [new recording](results.json), the unselected area stopped changing about 50 ms earlier in both launch orders. The lens still follows the same spring. The first response and the last part of the selection’s motion remain slower than SwiftUI in these samples.

## From lift to stable lettering

Xcode 27.3 sent a short tap and a 300 ms hold to the first tab on an iPad A16 simulator in iPadOS 27.3 on December 28, 2026. Each contact launched a fresh app. We used portrait at 820 × 1180 pt, light appearance, 2× and WebGL 2 in WKWebView. Each Web recording has its own SwiftUI reference. The host was an M2 Max running macOS 27.3.1. Other tests shared the machine.

The [previous run](../ink/README.md) missed one frame per tap. The threshold is more than 105 pixels of the 350 × 60 rail changing by more than 15 grayscale levels from the final frame. Separately, we counted any such pixel from x 354 through 579 pt to cover both other titles and the magnifier. This table shows the first sampled time after which each area stayed within its limit during the measured tail. Times are milliseconds after lift.

| Launch order | Other titles before | Other titles after | Rail before | Rail after | SwiftUI rail in new run |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Web first](taps.png) | 569.1 | 517.5 | 569.1 | 570.8 | 517.5 |
| [SwiftUI first](repeat.png) | 567.4 | 520.1 | 567.4 | 551.7 | 534.1 |

Both quick taps and both holds passed the strict check. No recorded frame after 550 ms exceeded the threshold. The first tap still had 130 changed pixels at 547.5 ms. The next sample showed 84 at 570.8 ms. We cannot tell when the count crossed the limit within that gap. In the reverse order the count fell from 130 at 536.7 ms to 85 at 551.7 ms. The selection still moves after the labels become stable. The [diagnostic report](results.json) retains each sample from 450 through 700 ms under `settling`.

Across 450 Web and 644 SwiftUI frames the gap beside Search stayed empty. The first visible tap response took 38.0 and 29.3 ms on Web versus 29.3 and 27.8 ms on SwiftUI. The Web holds settled in 402.0 and 418.5 ms versus 370.6 and 367.9 ms on SwiftUI. These are simulator observations. Physical latency and other device sizes remain open.

## Which frame can change texture size

The plate can pass its resting width while still compressing. On the returning side, its displacement is negative and its velocity positive. Only on that approach, with the pressure and lateral pull gone, can the dock switch to a 600 × 88 texture as soon as the projected width rounds to 600 pixels. It previously kept the padded 634 × 88 texture until the spring reached exact rest. The draw bounds, hit targets and pressure curve are unchanged.

In [eight controlled Chromium trials](grid.json) with a 2× tablet viewport on Apple Metal, the switch moved forward by 50 ms in each WebGL 2 trial. WebGPU matched the new WebGL 2 timings. These runs used stepped 60 Hz and 120 Hz clocks and a real browser renderer. They measure submitted texture sizes. Actual presentation is measured separately above.

The [replay](../../../../../../../../site/scripts/test-search-tablet.mjs) also checks both time origins on six SwiftUI recordings. The final Web module is `glassloom-61dd266cb5feb6af` from preview `9119d13404c9`. The [earlier module](../ink/results.json) is `glassloom-3e5736054b5f46ed`. A separate run on the earlier module verified five settled iPhone 17 screens and six iPad A16 screens in WKWebView, including submission of Lake Cove.

## Repeat

From the repository root, choose an unused HTML output path. Each viewer row shows the captured time. The late-frame count covers the movie, including frames between previews.

```sh
base=evidence/interaction/convergence/search-web/tablet/clock/presented
python3 scripts/view-search-pair.py target/search-recovery.html --taps --before "$base/ink" --after "$base/recovery"
```

To check the browser renderer with the extracted ZIP, set `GLASSLOOM_WEB_PACKAGE` to its glassloom-web directory. Use an Apple GPU with the site dependencies installed. Compare `grid` in each JSON file. When measuring the previous package, `--measure-webgl` records the old timings with the calibrated checks disabled.

```sh
node site/scripts/test-search-tablet.mjs --tap-clock --webgl target/recovery-webgl.json
node site/scripts/test-search-tablet.mjs --tap-clock --hardware target/recovery-webgpu.json
```

For new movies, follow the [paired capture instructions](../README.md#repeat-the-comparison). First use the default strict check. Regrade with `--record-late` in a new directory to inspect the samples around the cutoff.
