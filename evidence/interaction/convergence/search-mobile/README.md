# Search in the packaged Web example

The [XCTest](../../../../reference/search-web/SearchWebTests.swift) opens `explore.html` in a full-screen WKWebView on a disposable simulator. It uses the WebKit accessibility tree to tap Search and then Find places, waits for the software keyboard, dismisses its first-use introduction if present, types `77` and checks for the empty result. On iPad it also taps the background, verifies that Search retains the query with the keyboard closed, and taps the field again. Close must restore the original Search button position and remove the field and keyboard.

A separate `testSubmit` launches a fresh copy of the app on North Pier, types `Lake` and taps the software keyboard’s Search key. It checks that the list filters to Lake Cove, the keyboard and field disappear, and the destination reads Lake Cove in Lake district. This guards against the same Return key reopening Search when focus returns to the dock. Each report records the destination under `submitted`, separately from the eleven captured states.

## iPhone 17, iOS 27.3

The [full editing screen](phone-typed.webp), [control crops](phone.webp) and [accessibility frames](phone.json) cover a 402 × 874 pt viewport at 3×. The five rows show the initial dock, selection, focus, typing and return in order. The initial and returned dock both showed the refracted surface. An earlier cold start showed an opaque dock on first appearance. The fixed 800 ms wait before recording each state does not guarantee shader readiness.

| Element | Web bounds in pt | SwiftUI bounds in pt |
| --- | --- | --- |
| Search | (319, 791) 62 × 62 | (319, 791) 62 × 62 |
| Selected field | (88, 798) 286 × 48 | (88, 798) 286 × 48 |
| Focused field | (8, 402) 330 × 48 | (8, 490) 330 × 48 |
| Close | (346, 402) 48 × 48 | (346, 490) 48 × 48 |

The Web field and Close both sit 88 pt higher than their SwiftUI counterparts. The full screen shows a 28 pt gap between the bottom of the field and the WebKit input accessory area at y = 478. Both the field and the empty result at y = 136 stay visible. An earlier run put the empty result at y = −260 when WebKit scrolled the page. XCTest now checks that this message stays within the screen and above the keys.

## iPad A16, iPadOS 27.3

The [control crops](pad.webp) and [accessibility frames](pad.json) show the initial tabs, Search selection, focus, typing, outside tap and return in order at 820 × 1180 pt and 2×. The trailing Search control has a 44 × 44 pt hit area centered at (788, 54). SwiftUI reports 36 × 36 pt at the same center. Both [WebKit](pad-typed.webp) and SwiftUI place the focused field at (530, 32) with a 280 × 44 pt frame. Web adds a leading Close button where the SwiftUI reference has none.

The Web tab bank still has a separate circular Search button that changes to a back control showing the previous destination. SwiftUI keeps the magnifier inside the tab group and highlights it when selected.

An [earlier outside tap](pad-before.webp) on build `glassloom-5a7072eb57612281` collapsed the field but left the keyboard open. After the explicit blur, the [same tap](pad-outside.webp) restored the tabs and dismissed the keyboard. The query survived. Tapping the field again brought back the keyboard, and Close returned the Search button to its original position.

## Reproduce

The captures used macOS 27.3.1, Xcode 27.3 (27C47), XcodeGen, simulator runtime 27.3 (24C64), Python 3 with Pillow and WebP support, and the generated Web package. Run these commands from the repository root with a fresh output path for each run.

```sh
python3 scripts/check-webkit-search path/to/extracted-web iPhone-17 target/search-web-phone
python3 scripts/check-webkit-search path/to/extracted-web iPad-A16 target/search-web-pad
```

Each run binds a loopback-only HTTP server, builds the host and tests in a temporary directory and removes the build and simulator afterward. The output retains full screenshots, a lossless strip of 96-point crops at device scale, geometry, package identifiers and the XCTest log. Coordinates are in points from the top left. Keyboard bounds cover the keys and exclude the accessory bars.

The [grader](../../../../scripts/check-webkit-search) compares selected bounds against the [SwiftUI captures](../search-apple/README.md) within one point. On iPhone it checks the Search button and selected field, then horizontal position and size for the focused field and Close. On iPad it checks the trailing icon center and focused field bounds. The Web checks cover portrait states in light appearance with simulator input. Motion timing, physical touch, Safari browser chrome, dark appearance, reduced motion, split windows, landscape and full visual parity remain unverified.
