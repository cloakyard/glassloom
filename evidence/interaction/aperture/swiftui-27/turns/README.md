# Reversing a scene drag in Aperture

SwiftUI and the offline Web app both highlighted Whitewater, Blue hour, Spectrum and Blue hour in order. Blue hour was the only selected destination after release. In this build the first frame showing the new Web title came later on the outward drag. The largest observed difference was 83 ms on iPhone. Gaps in the SwiftUI recording leave the order on the return uncertain.

## The visible bar and its touch targets

On iPad, the system scene bar is 44 pt high and its selection is 36 pt high. The [earlier Web design](../README.md#matching-the-three-selection-shapes) measured 52 and 44 CSS px. All three Web groups now share the 44 and 36 dimensions, a 4 px gutter and **44 px high buttons**. The smaller selection still rises to the full held height. The SwiftUI material and shape groups in the reference are custom compositions with 52 pt plates. For consistency the Web pickers follow the system scene bar. On iPhone the three groups keep the 62 and 54 dimensions.

The [earlier iPad accessibility frames](ipad-before.json) included extra space on unselected tabs. WebKit reported Blue hour as 263 pt wide and Whitewater as 277 pt wide after it lost selection. Centering the fixed bar with automatic margins removed the translated area. WebKit now reports widths of 122, 108 and 110 pt both before and after the turn. The SwiftUI button widths were 121.5, 106.5 and 109 pt. WebKit's frames include the larger Web touch area.

The Web tablet bar sits 14 pt lower than the reference. An earlier drag from y = 32 pt moved the simulator window and kept Whitewater selected. The graded drag started at y = 46 pt inside both tabs. The Web header leaves room for the window controls. The earlier Web trial began before all the glass layers were ready. Only its accessibility frames are used here.

## Visible motion

Each strip shows SwiftUI on the left and the Web app on the right. From top to bottom, compare the last idle frame, pickup, the outward drag, the turn and settling. The nine requested times after contact were 180, 400, 480, 570, 750, 940, 1,060, 1,400 and 1,800 ms. Each image uses the nearest available frame from each recording. The actual times are in the reports. After contact, the paired frames differ in age by up to 37 ms.

![iPad A16 tab gestures in SwiftUI and WKWebView](ipad.png)

![iPhone 17 tab gestures in SwiftUI and WKWebView](iphone.png)

| Run | First Blue hour | Spectrum | Blue hour on return | Frames |
| --- | ---: | ---: | ---: | ---: |
| [iPad SwiftUI](ipad.json) | 414.3 ms | 547.7 ms | 977.7 ms | 182 |
| [iPad WKWebView](ipad.json) | 441.3 ms | 573.0 ms | 956.3 ms | 121 |
| [iPhone SwiftUI](iphone.json) | 450.7 ms | 604.0 ms | 1,080.7 ms | 195 |
| [iPhone WKWebView](iphone.json) | 533.7 ms | 663.7 ms | 1,030.3 ms | 121 |

The checker also reports the last old and first new accent times. On the return, the iPhone SwiftUI recording jumps from 989.0 to 1,080.7 ms. Web changes between 1,012.0 and 1,030.3 ms, inside that gap. The iPad SwiftUI interval is 891.0–977.7 ms and the Web interval is 941.3–956.3 ms. Neither recording establishes which changed first on the return.

Times start at the first UIKit touch receipt. The [checker](../../../../../scripts/check-aperture-pair.py) reads the display clock and counts cyan pixels in the central 57 pt of each symbol and title. It records the first frame in which the next destination has the largest count. On phones this includes the symbol. The threshold in 8-bit values requires blue above 154, blue minus red above 65 and green minus red above 38. At least 252 pixels identified the strongest accent in every recorded frame. This measures visible color transfer. It cannot establish the exact lens trajectory or input latency.

The in-frame clock had 104–119 distinct display targets per run. Its absolute residual at the 90th percentile ranged from 3.3 to 7.2 ms. Individual native frames reached 50.7 ms. Frame counts include unchanged display stamps and should not be interpreted as frame rates. The [page probe](../../../../../reference/aperture/SceneProbe.swift) waited for glass on all three groups, checked it at every delivered pointer event and confirmed the original destination through pointerup. The page and XCTest both reported Blue hour after settling.

## Coverage and limits

On December 28, 2026 the [XCTest fixture](../../../../../reference/aperture/SceneTests.swift) ran in portrait on macOS 27.3.1 (26C91), Xcode 27.3, iPadOS and iOS 27.3 Simulator. iPad A16 used 820 × 1180 pt at 2× and iPhone 17 used 402 × 874 pt at 3×. Both foreground apps used dark appearance, standard contrast, motion and transparency, the same photographs, Clear and Circle. WKWebView used WebGL 2. The fixture requested a 300 ms hold, a 320 ms sweep, a 200 ms pause, a 160 ms return and a 200 ms hold before release. Delivered contacts varied slightly in time and count. On iPhone the settled Web button boxes are 91–92 pt wide compared with 96.33 pt in SwiftUI.

The [offline browser checks](../../../../../site/scripts/test-aperture.mjs) ran in Chromium, Firefox and WebKit. Arrow Right, End and Home moved the visible focus ring, selected one tab and exposed the corresponding panel. Escape cancelled a held preview. A fresh drag committed once. The [separate tab checks](../../../../verification/tabs/README.md) cover disabled choices and repeated Return. The [Search study](../../../convergence/search-web/README.md) covers expansion from tabs.

These captures cover a single ordinary drag reversal per app and device. Repeat on physical devices with a finger and a trackpad, in light appearance, with Reduce Motion and on moving footage. Check differences in symbol weight, plate brightness and rim contrast. Spoken announcements, customizable page and sidebar layouts and match across other drag speeds remain open.

## Reproduce

Use Xcode 27.3 with the simulator runtime installed, XcodeGen, ffmpeg, Python with Pillow and NumPy, and the site's Node dependencies. Keep virtual machines stopped. Each capture creates and removes a dedicated simulator. Use a fresh capture directory. The raw timing recordings stay local.

```sh
node site/scripts/build-aperture.mjs
node site/scripts/test-aperture.mjs
scripts/capture-aperture-pair iPad-A16 target/Aperture.html target/scene-pair/iPad-A16
scripts/capture-aperture-pair iPhone-17 target/Aperture.html target/scene-pair/iPhone-17
python3 scripts/check-aperture-pair.py --capture target/scene-pair --output target/scene-graded
```

Run `python3 scripts/check-aperture-pair.py` alone to regrade the archived traces and both frame strips. The checker rejects missing clock samples, early selection, changes in accessible frames, lost glass and extra color transitions. If a recording starts with a display target before touch receipt, repeat that capture with a fresh directory.
