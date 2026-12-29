# Web badges on tabs and tree rows

The [Web controller](../../../ports/web/README.md#update-badges-without-moving-focus) updates one badge in place. Numeric zero clears it, while text `"0"` stays visible. A change can write one localized message to an existing status region. Refreshing the same value leaves that region alone.

The [browser results](web.json) cover the packaged module `glassloom-f25a67f8ae3caa35` on macOS 27.3.1 (26C91). Chromium 161, Firefox 162 and WebKit 27.2 each ran Light, Dark and mirrored Light at 402 × 874 at 3× and 820 × 1180 at 2×. The mirrored run also enabled reduced motion. Inputs included Playwright touch taps, keyboard navigation and synthetic touch drags. The [SwiftUI reference](../mobile-bars/README.md) used XCTest on iPhone 17 and iPad (A16) simulators running 27.3 (24C64).

## What passed

- The tab sequence started at Inbox with no badge, Saved with New and Explore with 12. Updating to 7, no badge and 128 kept focus and selection unchanged. A tap through the count selected Explore. Restoring values preserved every button's bounds.
- Changing a badge during a drag kept the original selection through cancellation. Repeating the drag and releasing switched destinations exactly once. Badge updates preserved the tab ink cache key and printed only the three titles in its canvas. A plain tab list also cleared its badges on teardown.
- [SwiftUI tree values](../../../reference/catalog/CatalogTests.swift) for Trails and Reports changed from Reviewed and zero to Pending and seven, then returned. Web matched the exposed row names and preserved focused rows and counts through disclosure. At 200% text a longer Arabic value fit the row. A long tab badge could truncate while retaining its full description.
- Chromium's accessibility tree exposed the three destination names, both badge descriptions, the host's pre-existing description and an atomic polite status region. The other engines passed DOM and focus checks. XCTest returned badge values on iPhone and empty strings on iPad despite visible badge ink. Web retains descriptions in both layouts. Spoken output remains unverified.

## Placement differences

The fixture used measured SwiftUI tab centers. Web targets kept a minimum height of 44 CSS px. The [comparison](compare.py) measured native red pixels against Web badge bounds before and after the update, 36 comparisons per viewport. Each badge stayed above the center on the trailing side without covering label text. Numbers below are maximum absolute differences in points.

| Viewport | Center x | Center y | Width | Height | Inset from tab top |
| --- | ---: | ---: | ---: | ---: | ---: |
| Phone | 1.234 | 0.167 | 0.646 | 0.334 | 0 |
| Tablet | 2.818 | 7.250 | 1.313 | 0.500 | 1 |

On tablet the Web tab is 48 px high and the native accessibility frame is 36 pt high. Aligning the badge to the upper edge puts its center farther above the Web tab midpoint. The Web fill uses darker red for white text contrast. Exact color, physical input latency, screen reader speech and a pixel comparison of moving glass remain open.

## Repeat

Use the site's installed Playwright browsers. Pass the extracted directory containing `navigation.mjs`, or omit it to test source. The final command compares the recorded browser report with the SwiftUI PNGs and requires NumPy and Pillow.

```sh
node site/scripts/test-badges.mjs /path/to/glassloom-web/glassloom-f25a67f8ae3caa35
python3 scripts/check-mobile-bars.py --check-recorded
python3 evidence/verification/badge/compare.py
```
