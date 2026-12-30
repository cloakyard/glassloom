# From a solid dock to live glass

These captures compare `glassloom-a76b965ed64a379d` and `glassloom-b29906564600f0ba` on December 30, 2026. Both use the same shader and the same interactive controls. Coastline now uses the dock's typography from the initial HTML paint, a blue solid palette while waiting, and the same tab geometry on both sides of the first GPU frame. The solid state has no refraction. The shader stays asynchronous and input stays available.

## First paint

In Chromium 161.0.8219.4 on macOS 27.3.1, the [capture script](../../../../../../site/scripts/measure-dock-startup.mjs) held the shader response until the first screenshot. It then recorded the same crop after WebGL 2 took over on ANGLE Metal, Apple M2 Max. These are touch-enabled viewports at 2×. No pointer was down. The live RGB pixels match across builds in all four crops.

The last two columns measure the mean absolute change per RGB channel out of 255 between the solid and live crops. The [offline test](../../../../../../scripts/test_webkit_search.py) uses the same rectangle in each pair, including labels and symbols. A smaller step measures the change during loading. It says nothing about how closely the optics match SwiftUI.

| Viewport | Earlier solid → glass | Revised solid → glass | Earlier step | Revised step |
| --- | --- | --- | ---: | ---: |
| 402 × 874 light | [Solid](previous/402-light-before.png) · [Glass](previous/402-light-after.png) | [Solid](latest/402-light-before.png) · [Glass](latest/402-light-after.png) | 56.23 | 22.95 |
| 402 × 874 dark | [Solid](previous/402-dark-before.png) · [Glass](previous/402-dark-after.png) | [Solid](latest/402-dark-before.png) · [Glass](latest/402-dark-after.png) | 15.54 | 7.95 |
| 820 × 1180 light | [Solid](previous/820-light-before.png) · [Glass](previous/820-light-after.png) | [Solid](latest/820-light-before.png) · [Glass](latest/820-light-after.png) | 80.75 | 41.70 |
| 820 × 1180 dark | [Solid](previous/820-dark-before.png) · [Glass](previous/820-dark-after.png) | [Solid](latest/820-dark-before.png) · [Glass](latest/820-dark-after.png) | 33.91 | 14.20 |

The [delayed module check](../../../../../../site/scripts/test-coast-startup.mjs) measures all three labels, buttons and icons, plus the Search symbol. Chromium 161, Firefox 162 and WebKit 27.2 kept their bounds, weights, tracking and colors through mount at 402 × 874, 820 × 1180 and 874 × 402 in both appearances. The old phone symbol grew from 22 to 25 px while the label shrank from 12 to 11 px. A wide Search dock now keeps its 17 px labels and tablet response when the host becomes short. Detaching Search restores the host's layout.

On the wide dock, the visible lettering could still move when the GPU began drawing. The [Chromium startup test](../../../../../../site/scripts/test-dock-startup.mjs) measures the vertical center of the ink in Route, separately from its hit area. With SwiftShader, the shift fell from +0.99 to −0.01 CSS px in light mode and +0.95 to −0.05 in dark mode. The earlier run here used `glassloom-6507b5105eb66a5e`, the build just before cap alignment. Engines without CSS text box trimming retain their default line metrics.

## Holding a tab through startup

The same Chromium test holds a browser-routed touch on Route, drags to Saved and waits for a stationary grip. It releases the program completion gate while the finger stays down. Cancel returns to Guide without changing selection.

| Width | Earlier jump in width / height / center | Revised jump | Hit box |
| --- | ---: | ---: | ---: |
| 402 px | 23.84 / 14.00 / 4.54 px | 0 / 0 / 0 px | 94 × 54 px |
| 820 px | 16.00 / 4.70 / 3.20 px | 0 / 0 / 0 px | 81 × 44 px |

Reduced Motion had no jump on either build. An early test used a 600 ms timer. On a busy host it sampled the tablet grip at x 337.35 before it had reached Saved at x 466.5. That comparison mixed drag travel with the renderer change. The test now requires arrival and four stable samples before opening the gate, with the same 0.05 px limit at the first live frame.

## Simulator checks

Xcode 27.3 (27C47) ran the [portrait fixture](../../../../../../reference/search-web/SearchWebTests.swift) in standard light appearance on fresh iOS and iPadOS 27.3 simulators. The two UTM guests were stopped. Both devices used XCTest taps and the software keyboard to submit Lake Cove. All 49 accessibility rectangles matched the [previous run](../interruptions/README.md). The two visits in each row used separate WKWebView launches. No network delay was added.

| Device and control strips | Time from interactive to live glass | Link interval | Second visit | Opening and returned Search |
| --- | ---: | ---: | ---: | --- |
| [iPhone 17](phone/controls.webp) | [1,816 ms](phone/startup.json) | 1,438 ms | 139 ms | [Identical](phone/rest.json) |
| [iPad A16](pad/controls.webp) | [2,223 ms](pad/startup.json) | 1,661 ms | 139 ms | [Solid on opening](pad/rest.json) |
| [iPad A16 repeat](pad-repeat/controls.webp) | [1,511 ms](pad-repeat/startup.json) | 1,185 ms | 148 ms | [Identical](pad-repeat/rest.json) |

The tablet opened at RGB 186, 219, 237 and returned at 132, 169, 198. The pixel grader recognized the opaque palette, even though the controls were functional. The first recorded press followed the page's live signal by 353 ms. That signal is distinct from the earlier screenshot and physical display time. A fresh tablet launch on the same build passed the strict pixel check. The first two runs overlapped other tests. They do not establish a startup speedup, frame pacing or physical touch latency.

### Rotating while typing

The [iPad](pad/rotation.json) and an [iPhone repeat](phone/rotation.json) matched all 66 [prior rotation rectangles](../rotation/README.md) and opened Lake Cove after the landscape tap. On the first phone run, the keyboard closed but XCTest did not find the destination in five seconds. Its [last four measurements](phone/before-missed-tap.json) include a fractional field position at the time of the tap. The captured image also showed a displaced glass layer. The test now retains an extra screen and bounds on a failed destination check. The single failure does not establish why the tap missed.

## Keeping glass under the field when the keyboard moves

The [earlier iPhone capture](viewport/phone-before.webp) shows an empty glass capsule above the search text. A visual viewport change can move a field without changing its width or height. The window and the document can both stay still. In that case a size observer alone misses the move. The [shared surface](../../../../../../ports/web/surface.mjs) now combines these notifications with the next geometry check. A redundant signal can reuse the frame when the backdrop has a stable key.

A separate Chromium WebGL 2 replay on the M2 Max isolated this behavior. The page was 874 × 402 at 2× with reduced motion. With Lake in the field, the test moved the top of a 110 CSS px viewport from 0 to 95. The field moved from y = 33 to y = 128. Each crop covers x = 500 to 850 and y = 0 to 197. The last column compares each pair of crops pixel by pixel.

| Build | After the pan | After a redundant window resize | Changed RGB pixels |
| --- | --- | --- | ---: |
| `glassloom-b29906564600f0ba` | [Detached](viewport/before.png) | [Realigned](viewport/before-resize.png) | 91,520 |
| `glassloom-9053855589437a01` | [Aligned](viewport/after.png) | [Unchanged](viewport/after-resize.png) | 0 |

On the earlier build, WebGL draw counts stayed at 6 through the pan, then rose to 7 on the window resize. The revised build reached 7 on the pan and stayed at 7 on resize. The [regression test](../../../../../../site/scripts/test-dock-startup.mjs) checks the rim through scroll, resize and a virtual keyboard overlay. It also taps Lake Cove. The [offline check](../../../../../../scripts/test_webkit_search.py) compares the archived RGB pixels.

On hardware WebGPU the queue submission count rose from 3 to 4 when the field moved and to 5 on return. Neither extra window resize submitted work. In the [panned](viewport/gpu-95scroll.png) and [rechecked](viewport/gpu-95window.png) pair, 69 pixels along one row of the lower edge differed by one RGB level out of 255. The [return](viewport/gpu-0resize.png) and [second check](viewport/gpu-0window.png) showed the same difference. The crop moved 190 device pixels for 95 CSS pixels of travel. These desktop tests use simulated keyboard changes.

Xcode repeated the six rotation states with this build. Both the [iPhone](viewport/phone-rotation.json) and [iPad](viewport/pad-rotation.json) matched the earlier 66 rectangles and opened the destination. The [new iPhone capture](viewport/phone-after.webp) shows one field. The eight light and dark first-paint crops on this build matched the revised crops above byte for byte. The controlled WebGL replay isolates the drawing issue. A passing simulator rerun cannot rule out an intermittent missed tap.

### First display after the viewport change

The same package went through portrait expansion, keyboard input, close and submission on fresh simulators. Both visits used a new WKWebView. The first capture and the live signal can occur at different times. All 49 rectangles still matched the earlier build.

| Device | Interactive to live | Link interval | Second visit | Opening and returned Search |
| --- | ---: | ---: | ---: | --- |
| [iPhone 17](viewport/phone/controls.webp) | [2,325 ms](viewport/phone/startup.json) | 1,871 ms | 177 ms | [Solid on opening](viewport/phone/rest.json) |
| [iPad A16](viewport/pad/controls.webp) | [1,445 ms](viewport/pad/startup.json) | 1,263 ms | 165 ms | [Identical](viewport/pad/rest.json) |
| [iPhone 17 repeat](viewport/phone-repeat/controls.webp) | [2,814 ms](viewport/phone-repeat/startup.json) | 2,089 ms | 182 ms | [Solid on opening](viewport/phone-repeat/rest.json) |

The phone showed its solid launch palette in both attempts and live glass on both returns. The iPad opened with live glass. All submissions succeeded. These checks keep the pixel comparison separate from geometry and input. The startup figures come from simulators on a shared development machine, with concurrent browser checks.

## Repeat

Set `GLASSLOOM_WEB_PACKAGE` to the extracted Web package. Use a new output folder for each capture and run one simulator at a time.

```sh
node site/scripts/test-coast-startup.mjs
node site/scripts/test-dock-startup.mjs
node site/scripts/measure-dock-startup.mjs "$GLASSLOOM_WEB_PACKAGE" target/dock-crops
python3 -m unittest scripts.test_webkit_search.SearchRestingPixels
for model in iPhone-17 iPad-A16; do
  python3 scripts/check-webkit-search "$GLASSLOOM_WEB_PACKAGE" "$model" "target/dock-$model" --profile-startup --require-matched-rest
done
```
