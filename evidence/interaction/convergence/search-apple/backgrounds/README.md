# iPhone search over solid colors

Each folder contains a separate run of the [SwiftUI search fixture](../../../../../reference/search-tabs/SearchTabs.swift) on an iPhone 17 simulator in portrait and light appearance. The background is the only change to the generated app. Its sRGB components are the three hex bytes divided by 255. The [XCTest](../../../../../reference/search-tabs/SearchTabsTests.swift) launches the app, taps Search, taps the field and taps Close. It waits 0.8 seconds before each screenshot.

| Background | Listen | Search selected | Field focused | Returned |
| --- | --- | --- | --- | --- |
| Gray #777777 | [Start](777777/start.webp) | [Selected](777777/selected.webp) | [Focused](777777/focused.webp) | [Returned](777777/returned.webp) |
| Sand #e6cc99 | [Start](e6cc99/start.webp) | [Selected](e6cc99/selected.webp) | [Focused](e6cc99/focused.webp) | [Returned](e6cc99/returned.webp) |
| Plum #301c45 | [Start](301c45/start.webp) | [Selected](301c45/selected.webp) | [Focused](301c45/focused.webp) | [Returned](301c45/returned.webp) |

Captured on macOS 27.3.1 (26C91) with Xcode 27.3 (27C47), XcodeGen 2.49.1 and iOS 27.3 (24C64). The simulator viewport is 402 × 874 pt at 3×. Each lossless WebP is 1206 × 288 pixels. The crop starts at x 0 and y 770 pt, or y 462 pt while focused.

All twelve strips matched the RGB pixels of their source PNG crops. All three runs matched the [original accessibility frames](../phone.json), including the keyboard, field focus and restored selection. These settled strips support tint comparisons. They leave motion, hardware touch, dark appearance, textured backgrounds and iPad behavior unverified.

## Reproduce

From the repository root, use the tools above and Python 3 with NumPy and Pillow with WebP support. Each capture needs a new folder.

```sh
output=$(mktemp -d)
for color in 777777 e6cc99 301c45; do
  scripts/capture-search-tabs iPhone-17 "$output/$color" "$color"
  python3 scripts/export-search-background.py "$output/$color" "$output/strips"
done
```

The optional color argument selects a light appearance and skips video recording. Omitting it preserves the [original capture procedure](../README.md).
