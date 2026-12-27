# Closing Search above the iPhone keyboard

**Close moves toward the Search circle while the keyboard recedes faster.** At 108.3 ms the × had covered 62% of its vertical path in both recordings. The visible keyboard edge had covered 72% in the first and 64% in the second. A direct link between the two positions would put the × too low.

The [SwiftUI fixture](../../../../../reference/search-tabs/SearchTabs.swift) ran twice in light appearance on a portrait iPhone 17 simulator with iOS 27.3, 402 × 874 pt at 3×. [XCTest](../../../../../reference/search-tabs/SearchTabsTests.swift) tapped Search, tapped the field to show the keyboard, then tapped **Close** at the trailing edge. The [two recordings](../repeats/README.md) used macOS 27.3.1 and Xcode 27.3 (27C47). Both tests confirmed a return to Listen and the disappearance of the field. These samples cover dismissal from editing. The leading Back action before editing still needs a separate reference.

## Motion

Coordinates are points from the top left. The [measurements](close.csv) retain repeated positions and the original order. Zero is the last frame with the keyboard edge at rest, before its first displacement beyond y 547. The mark remains centered near (370, 514) as its visible upper radius grows from about 24 pt to 33 pt. The touching finger and the exact release time are absent from the recording.

| Elapsed | Close center, take 1 | Close center, take 2 | Keyboard top, take 1 / take 2 |
| --- | --- | --- | --- |
| 0 ms | 369.5, 514.2 | 369.5, 514.2 | 546.0 / 546.0 |
| 48.3 ms | 366.5, 561.8 | 366.5, 561.8 | 651.3 / 621.0 |
| 108.3 ms | 357.5, 704.5 | 356.8, 704.5 | 781.0 / 757.0 |
| 126.7 ms | 355.8, 729.8 | 355.8, 729.8 | 804.3 / 787.7 |

Use the [settled bounds](../phone.json) to normalize vertical travel. For the ×, `closeProgress = (closeY − 514) / 308` uses the focused Close center and the restored Search center at (350, 822). The observed x coordinates stay within 1 pt of `370 − 20 × closeProgress`. For the keyboard, `keyboardProgress = (keyboardTop − 546) / 328` uses the visible top edge including the accessory row and the screen bottom. The accessibility frame starts lower at y 590. Linear interpolation puts the × halfway down at about 91 and 95 ms, compared with 72 and 86 ms for the keyboard. Uneven sampling and repeated positions limit timing precision.

## Verify and regenerate

From the repository root with Python, NumPy and Pillow, run the following command to recalculate the CSV from the saved samples.

```sh
python3 scripts/check-search-close.py
```

The [first](close-1.png) and [second](close-2.png) sheets each hold 28 consecutive grayscale crops, read across each row. Each crop spans x 340–402 pt and begins 2 pt above the visible upper rim. [Frame metadata](frames.json) stores the absolute top in pixels and presentation timestamps in units of 1/600 second. The verifier locates the rim using the first row with over ten pixels brighter than 93 in x 340–390 pt. It locates the dark × by comparing both diagonals with the vertical and horizontal axes, then measures the distance to the rim. `rimRadius` describes visible glass, independent of the hit target.

Each keyboard profile contains one row per video frame. Each pixel is the median gray level across x 25–80 pt at that screen height, starting at y 470 pt. The first five consecutive values above 183 locate the top edge. The profiles discard individual keys and labels.

To regenerate using FFmpeg and the original local movies, supply both recordings and their zero-based starting frames. Use a separate output directory when comparing new material.

```sh
python3 scripts/check-search-close.py --directory target/release03/close-check \
  --movie target/release03/search-1/movie.mov 491 \
  --movie target/release03/search-2/movie.mov 512
```

For new runs follow the [capture instructions](../README.md). Locate the resting Close mark eleven frames before the last stationary keyboard sample and inspect the resulting crops before keeping them. The original zero frames were 502 and 523. These 28-frame windows end at 185.0 and 183.3 ms, before the × overlaps the returning magnifier. The first-use keyboard introduction obscures parts of the search field in both movies. The field trajectory, final handoff, physical touch timing, other orientations and iPad dismissal remain outside this measurement.
