# Starting a refresh during a pull

This study records the first elastic response. The [follow-up comparison](../return/README.md) covers the current pickup and return animation, including the iPad difference below.

A short pull should leave the current data in place. On a longer pull in a SwiftUI scroll view the refresh began while the finger was still down. The original browser control waited for release and an 80 px drag could trigger it even on a 2× enlarged pane. With the browser threshold expressed in local coordinates the enlarged pane now requires the same distance relative to its controls.

The [Web controller](../../../../ports/web/refresh.mjs) offers both responses. The default allows a retreat before release. With `response: "elastic"` the first 10 px cover pickup, the next 60 px track the finger directly and the remaining travel meets increasing resistance. For an excess distance d and a pane height h, the extra travel is 0.55d / (1 + 0.55d / h). This run used a 96 px trigger. It fires once even if the same finger crosses the threshold again. This version cleared the offset on release. The application supplies the progress indicator, manual action and loading state.

## Simulator comparison

On December 29, 2026 Xcode 27.3 (27C47) ran the [same XCTest](../../../../reference/search-web/RefreshProbeTests.swift) on separate iPhone 17 and iPad A16 simulators with the 27.3 runtime. Host macOS 27.3.1 (26C91), Apple M2 Max. Each foreground app had a 320 × 360 pt scroll pane in portrait. Standard light appearance, contrast, motion and transparency were recorded by the native probe. Each drag started at (180, 270) with 120 ms press, requested speed 260 pt/s and 220 ms held at the end. A separate tap activated the Refresh button.

| Action | SwiftUI phone | Web phone | SwiftUI tablet | Web tablet |
| --- | --- | --- | --- | --- |
| Pull 36, 64, 80 or 90 pt | No action | No action | No action | No action |
| Pull 100 pt | Refresh | Refresh | No action | Refresh |
| Pull 108, 120, 150, 220 or 290 pt | One refresh each | One each | One each | One each |
| Tap Refresh | One refresh | One | One | One |
| Pan up 112 pt | Scroll 102 pt | 102 pt | 101 pt | 93 pt |

[SwiftUI phone](swiftui/iPhone-17.json) · [Web phone](web/iPhone-17.json) · [SwiftUI tablet](swiftui/iPad-A16.json) · [Web tablet](web/iPad-A16.json)

**23 of 24 actions agreed.** The [native probe](../../../../reference/search-web/RefreshProbe.swift) observed SwiftUI’s own scroll recognizer. A requested 100 pt drag produced 90 pt of recognized travel on the phone and 84.5 pt on the tablet. The [WKWebView fixture](../../../../reference/search-web/RefreshProbe.html) measured 100 pt in both. The tablet discrepancy remains open. Web traces came from module `glassloom-6e9d41aac3d12ada`. Only the unrelated collection module changed in the subsequent package. The offline check reports the disagreement and rejects any additional ones.

## Motion at matched positions

The [browser replay](../../../../site/scripts/test-refresh-response.mjs) feeds both sets of native pan translations to the controller with the same 10 px pickup allowance. These are synthetic positions independent of real input delivery. Each Chromium 161, Firefox 162 and WebKit 27.2 run covers 554 samples from 20 downward pulls. The runs use light at 1× and dark with reduced motion at 2×. The page also checks a routed pointer reversal, cancellation from the progress callback, Escape, a short pull, a scaled release and keyboard activation. Layout bounds are sampled once per press.

| Measurement | [Earlier controller](before.json) | [Elastic response](after.json) |
| --- | ---: | ---: |
| Mean absolute travel error at 1× | 23.084 pt | 2.298 pt |
| Mean absolute travel error at 2× | 30.550 pt | 2.298 pt |
| Largest travel error across either scale | 86.67 pt | 29.502 pt |
| Action count correct both before and after lift | 12/120 | 120/120 |

The earlier controller exposed only a progress fraction. The earlier travel column uses that fraction times its 64 px threshold as a linear comparison. The elastic response reports actual displacement. Mean error before activation was 0.029 pt and maximum error was 0.246 pt. SwiftUI temporarily changes its inset while the native refresh runs for 180 ms. The Web response continues along the same curve. The largest differences occur during this interval. Spinner appearance, the return animation after lift, assistive announcements, trackpad momentum, physical touch and frame presentation are still unverified.

## Reproduce

The first two commands use the saved captures. For a fresh comparison install XcodeGen and the matching simulator runtime, then supply an extracted Web preview and new output directories. Each run creates and removes one simulator at a time.

```sh
scripts/check-refresh-response --check-recorded
node site/scripts/test-refresh-response.mjs
scripts/check-refresh-response --swiftui target/native-refresh
scripts/check-refresh-response --web target/web-refresh --package target/unpacked/glassloom-web --reference target/native-refresh
```

To replay the earlier behavior, pass the module directory from the preview at `6cc8febdf` followed by `--baseline` to the browser test.
