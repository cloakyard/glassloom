# Search from a tab bar

**The iPhone transition has two stages.** On the first tap, the previous destination contracts to its symbol while Search expands into a text field beside it. Tapping that field brings up the keyboard, moves the field above it and makes room for a trailing Close button. Close returns to the previous destination.

This [SwiftUI fixture](../../../../reference/search-tabs/SearchTabs.swift) applies `searchable` to the TabView and sets `tabViewSearchActivation(.searchTabSelection)`. In a separate exploratory build, putting `searchable(isPresented:)` and `searchFocused` on the Search destination’s NavigationStack produced an inline fourth tab and a navigation field at the top of the phone. Modifier placement matters.

## iPhone 17, iOS 27.3

The portrait viewport was 402 × 874 pt at 3×. Coordinates below are points from its top left. The [native crops](phone.webp) and [accessibility frames](phone.json) cover Listen, Search selected, focus and Close in order. The reported keyboard frame covers only the keys, excluding the bar above them.

| State | Leading control | Search | Trailing control |
| --- | --- | --- | --- |
| Listen | Three tabs at x 21–311 | Circle at (319, 791), 62 × 62 | — |
| Search selected | Listen symbol at (28, 798), 48 × 48 | Field at (88, 798), 286 × 48 | — |
| Field focused | — | Field at (8, 490), 330 × 48 | Close at (346, 490), 48 × 48 |

The [expansion trace](expansion.csv) shows why moving both ends of the field by the same fraction loses the native motion. Search first grows on contact. Its outer edge moves from x 381 to 389.3 before the tab group contracts. The field’s right edge then pulls inward to x 328 at 102 ms and returns to x 374. Its left edge passes x 88, reaches x 85 around 197 ms and settles near x 88. The left control narrows past its final size before recovering. The two inner edges disappear briefly in the thresholded scan, so those entries are blank.

Time zero is the last recorded frame before the tab bank shrank by over 10 pt. The [56 video samples](phone-strips.png) preserve the native horizontal scale with 19 grayscale scan lines per frame. The grader takes the 80th percentile across the lines, then finds spans above 118 gray levels at least seven pixels wide. It reads original [presentation timestamps](times.json) from the simulator recording. Dropped or duplicate positions can affect the apparent speed, especially over the first 50 ms. This measures one visible expansion, without a touch-down timestamp or a physical refresh-rate claim.

## iPad A16, iPadOS 27.3

At 820 × 1180 pt and 2×, the upper centered tab bar includes a magnifying glass. Selecting it adds a trailing Search button at (770, 36) measuring 36 × 36 pt. Tapping the trailing button hides the centered row and expands the field to (530, 32) measuring 280 × 44 pt. The field stays at the top while the keyboard appears. The focused field has no adjacent Close button. Tapping the page restores the centered tabs with Search selected. Tapping Listen then restores the starting state. The [native crops](pad.webp) and [accessibility frames](pad.json) show the initial row, Search selection, toolbar tap, focused field, dismissal and return in that order.

## Repeated gestures

The [three launches](repeats/README.md) show how recording intervals affect the first 40 ms. In [two returns from editing](close/README.md), Close travels toward the original magnifier, trailing the keyboard edge. Time zero is defined separately for each gesture.

## Reproduce

Use macOS with Xcode 27.3 (27C47), XcodeGen, the 27.3 simulator runtime (24C64), FFmpeg, Python, NumPy and Pillow with WebP support. The [XCTest](../../../../reference/search-tabs/SearchTabsTests.swift) uses synthetic portrait taps on a disposable device. Run from a full checkout.

```sh
python3 scripts/check-search-tabs.py
scripts/capture-search-tabs iPhone-17 target/search-phone
scripts/capture-search-tabs iPad-A16 target/search-pad
python3 scripts/check-search-tabs.py --phone target/search-phone --pad target/search-pad
```

The final command refreshes the settled screenshots and accessibility frames. To refresh the movie trace, locate 56 consecutive frames spanning the initial lift and expansion in the phone movie. Pass `--movie target/search-phone/movie.mov --first N` to the grader, with the zero-based index of the first frame. The recorded sweep started at frame 305 in an earlier run of the same app. Native captures used macOS 27.3.1 and light appearance. The keyboard’s first-use introduction could obscure typing, so these checks exclude text entry. Dark appearance, landscape, split windows, pointer input, interruption, reduced motion, physical touch and cross-platform visual parity remain open.
