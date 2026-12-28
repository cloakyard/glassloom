# Web button tint during a hold

[Glass buttons](../../../../ports/web/button.mjs) use one tint for the CSS face and another for touch feedback over live glass. The two values can differ when the input changes. The controller now writes each tint only when its value changes. A zero override stays in place until the pressure returns to rest.

The default touch face has separate springs for size and tint. Once the tint reaches full strength it can stop requesting updates during a hidden overshoot. Geometry still drives the visible motion. The release retains its analytical velocity. Custom springs and scale overrides keep the shared curve because their overshoot can change the visible size.

## Paired results

The [replay](../../../../site/scripts/test-button-tint.mjs) ran on Apple M2 Max with macOS 27.3.1 (26C91) on December 29, 2026. Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 each ran 36 trials at 390 × 844 CSS pixels and 2× scale. The previous module was `glassloom-4b52b9662cfeab0b` from `a4addaf8a`. The revised module was `glassloom-138ed74c6b57c0bd`.

The [108 trials](paired.jsonl) cover standalone, navigation and custom buttons with synthetic touch, mouse and pen events, at 60 and 120 Hz on a virtual clock with Reduce Motion on and off. Each sequence held for 650 ms, dragged outside and back, released, caught the returning face, cancelled, tapped again and switched input. All **27,702 samples** matched the previous module exactly for both tint values, scale, visible width and cumulative optical invalidations.

| Work | Before | After |
| --- | ---: | ---: |
| Calls to set or remove tint properties, all trials | 18,192 | 12,357 |
| Repeated writes of the same tint | 5,835 | 0 |
| Animation callbacks, all trials | 9,096 | 8,802 |
| Animation callbacks, standalone sequences starting with touch | 921 | 726 |
| Animation callbacks, navigation sequences starting with touch | 921 | 822 |
| Animation callbacks, custom sequences starting with touch | 951 | 951 |

The last three rows count six trials each with motion enabled. At 500 ms into the first hold, all twelve default touch trials were idle. Previously all twelve still requested a frame. The custom button continued to request frames in all six trials in both builds. These counts measure browser API calls and controller callbacks. GPU submissions, physical touch latency and elapsed CPU time remain unmeasured.

Rerunning the [ownership and native input checks](../README.md) reproduced the previous results for activation, single presses, repeated taps and dwell times, apart from the package name. The iOS and iPadOS 27.3 SwiftUI samples were recorded earlier. The existing gap in fast repeated taps remains. WebKit's mean width error for the third tap was 4.93 pt.

## iPhone and iPad touch checks

XCTest drove the same two extracted builds in WKWebView on [iPhone 17](mobile/iPhone-17.json) and [iPad A16](mobile/iPad-A16.json) simulators with iOS and iPadOS 27.3 (24C64), Xcode 27.3 and macOS 27.3.1 (26C91). Both used portrait orientation and standard motion. Each of the four mounted buttons and an identically styled HTML button without a Glassloom controller received a tap, 900 ms press, drag 160 CSS px to the right and fresh tap. All 40 sequences had trusted primary touch down and up events. Each target received a browser click for both taps. None received a click for the long press or the drag outside.

At 550–552 ms into the press, both standalone and navigation faces measured 160 CSS px over unchanged 144 × 44 targets with both tint channels at full pressure. Across both devices the number of controllers requesting another frame at this sample fell from four to zero. All four restarted their animation on release. At the end of the outside drag and 750 ms after every release the size was back to 144 px, both tint overrides were cleared and no frame was pending.

The [page](../../../../reference/search-web/Button.html) records target width, face width, scale, fallback pressure, live pressure and frame demand in that order. It exercises the packaged controls and styles without a GPU canvas. Frame demand is a controller signal. Physical touch, the moment the glass appeared on screen and GPU work are outside this comparison.

## Reproduce

Build separate Web packages with `node ports/web/build.mjs "$output"` in the two checkouts. Set `current` and `previous` to their absolute package directories. The paired replay checks each sample and counts work. Omit the previous module to exercise the current package alone.

```sh
node site/scripts/test-button-tint.mjs "$current"/glassloom-* "$previous"/glassloom-*
node site/scripts/test-button-ownership.mjs "$current"/glassloom-*
node site/scripts/replay-button-input.mjs
node site/scripts/replay-button-input.mjs --retaps
node site/scripts/replay-button-input.mjs --dwell
python3 scripts/check-webkit-button --check-recorded
python3 -m unittest scripts.test_webkit_button
```

For live simulator tests use a Mac with Xcode 27.3, both simulator profiles and XcodeGen. The script creates and removes one simulator at a time.

```sh
scripts/check-webkit-button --capture "$previous" "$current" target/button-touch
```
