# Search in the packaged Web example

These captures used `glassloom-f187e78f1b108bb0` from the ZIP with SHA-256 starting `c590a292fd51`. The reports include the exact hashes of `explore.html` and `explore.mjs`. They cover the [neutral light appearance](../search-web/README.md#search-material-on-a-matched-background), portrait touch and software keyboards. Hardware Tab navigation, high contrast and split views need separate checks on devices.

The [XCTest](../../../../reference/search-web/SearchWebTests.swift) opens `explore.html` in a full-screen WKWebView on a disposable simulator. It uses the WebKit accessibility tree to tap Search and then Find places, waits for the software keyboard, dismisses its first-use introduction if present, types `77` and checks for the empty result. The iPhone test taps Close. The iPad test taps the background, verifies that Search retains the query with the keyboard closed, reopens the field and taps the background again before using Back to tabs. Both paths must restore the Search button and dismiss the field and keyboard.

A separate `testSubmit` launches a fresh copy of the app on North Pier, types `Lake` and taps the software keyboard’s Search key. It checks that the list filters to Lake Cove, the keyboard and field disappear, and the destination reads Lake Cove in Lake district. This guards against the same Return key reopening Search when focus returns to the dock. Each report records the destination under `submitted`, separately from the eleven captured states.

## Search handoff replay

After the press and release changes, the extracted ZIP `483caf580053` (`glassloom-9073601a6dee7105`) passed the same two XCTest paths on each simulator. The 11 accessibility snapshots matched the previous positions and both software keyboards submitted Lake to open Lake Cove. The tests used the same host, runtimes and light portrait appearance as the original captures.

| Simulator | Captures | Observations |
| --- | --- | --- |
| iPhone 17 | [Five states](handoff/phone.webp) · [bounds](handoff/phone.json) | The first capture showed live glass. The 330 × 48 pt field at (8, 422) left 8 pt above the WebKit accessory. Close restored the tabs. |
| iPad A16 | [Six states](handoff/pad.webp) · [bounds](handoff/pad.json) | The first capture showed the opaque fallback. The later rows show glass. Tapping outside the 280 × 44 pt field dismissed the keyboard and preserved the query for reopening. |

These captures show settled controls. The [browser pressure replay](../search-web/README.md#holding-reversing-and-changing-input) measures the first steps on a controlled clock. Recording physical touch through the transition and measuring the first displayed glass frame remain open.

## iPhone 17, iOS 27.3

The [full editing screen](phone-typed.webp), [control crops](phone.webp) and [accessibility frames](phone.json) cover a 402 × 874 pt viewport at 3×. The five rows show the initial dock, selection, focus, typing and return in order. This run showed refraction in the first capture. An [earlier cold start](phone-cold.webp) on `glassloom-92316ea0eb41334b` showed an opaque dock until the next capture. The [startup trace](startup/README.md) recorded 2,391 ms before WebGL 2 became live on a fresh simulator and 358 ms on relaunch. An 800 ms pause can capture the fallback.

| Element | Web bounds in pt | SwiftUI bounds in pt |
| --- | --- | --- |
| Search | (319, 791) 62 × 62 | (319, 791) 62 × 62 |
| Selected field | (88, 798) 286 × 48 | (88, 798) 286 × 48 |
| Focused field | (8, 422) 330 × 48 | (8, 490) 330 × 48 |
| Close | (346, 422) 48 × 48 | (346, 490) 48 × 48 |

The field now leaves **8 pt above the keyboard accessory**, down from 28 pt. WebKit inserts a 68 pt accessory area from y = 478 to 546, with a 48 pt toolbar inside it. The Web field and Close consequently sit 68 pt higher than their SwiftUI counterparts. The top of the keyboard keys is at y = 590 on both. The empty result is visible at y = 136. An earlier run put it at y = −260 when WebKit scrolled the page. XCTest now checks that this message stays within the screen and above the keys.

The [viewport readings](phone-viewport.json) came from diagnostic copies of the earlier package, first unmodified apart from measurement, then with the dock correction. A script recorded client rectangles on viewport resize and scroll and read safe-area padding from a hidden element. WebKit kept the document height at 874 and the top and bottom safe areas at 62 and 34. It shrank the visible height to 478 and panned the page by 396. Client rectangles already reflected that pan. The dock now accounts for the difference between `visualViewport.offsetTop` and `visualViewport.pageTop - scrollY`. The example applies the correction through its bottom inset. A transform alone made the Close accessibility frame 20 pt taller than its visible circle.

## iPad A16, iPadOS 27.3

The [control crops](pad.webp) and [accessibility frames](pad.json) show the initial tabs, Search selection, focus, typing, outside tap and return in order at 820 × 1180 pt and 2×. The central Search button now sits inside the tab group with a 49 × 44 pt hit area centered at (531.5, 54). The trailing Search control has a 44 × 44 pt hit area centered at (788, 54). SwiftUI reports 49 × 36 pt and 36 × 36 pt respectively when selected. Both [WebKit](pad-typed.webp) and SwiftUI place the focused field at (530, 32) with a 280 × 44 pt frame and no adjacent Close button.

The first row shows the opaque fallback. The following five rows show live glass. An [earlier iPad capture](pad-cold.webp) with `explore.html` hash starting `caacd0432b04` also showed an opaque dock on first appearance. The measured bounds and software keyboard submission were identical across the two runs. A consistently translucent first frame remains unverified.

An [earlier outside tap](pad-before.webp) on build `glassloom-5a7072eb57612281` collapsed the field but left the keyboard open. After the explicit blur, the [same tap](pad-outside.webp) restored the tabs and dismissed the keyboard. The query survived. Tapping the field again brought back the keyboard. A second outside tap followed by the central Back to tabs control restored the original state. The SwiftUI fixture used the previous destination tab for its final tap.

## Reproduce

The captures used macOS 27.3.1, Xcode 27.3 (27C47), XcodeGen, simulator runtime 27.3 (24C64), Python 3 with Pillow and WebP support, and the generated Web package. Run these commands from the repository root with a fresh output path for each run.

```sh
python3 scripts/check-webkit-search path/to/extracted-web iPhone-17 target/search-web-phone
python3 scripts/check-webkit-search path/to/extracted-web iPad-A16 target/search-web-pad
```

Each run binds a loopback-only HTTP server, builds the host and tests in a temporary directory and removes the build and simulator afterward. The output retains full screenshots, a lossless strip of 96-point crops at device scale, geometry, package identifiers and the XCTest log. Coordinates are in points from the top left. Keyboard bounds cover the keys and exclude the accessory bars.

The [grader](../../../../scripts/check-webkit-search) compares selected bounds against the [SwiftUI captures](../search-apple/README.md) within one point. On iPhone it checks the Search button, selected field, focused field and Close. For the last two it adjusts the expected vertical position using the measured toolbar container and keyboard bounds. On iPad it checks the central Search position and width, the trailing icon center and focused field bounds. The Web checks cover portrait states in light appearance with simulator input. Motion timing, physical touch, Safari browser chrome, dark appearance, reduced motion, split windows, landscape and full visual parity remain unverified.
