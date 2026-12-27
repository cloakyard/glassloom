# Reversing a drag from Search on iPad

**The lens moved over Listen and Places while the page stayed on Explore.** All four drags ended on Saved. The page changed in the same recorded frame in which the detached Search button disappeared. The keyboard was absent before and after each drag. XCTest confirmed the final selected tab and absence of a search field.

The [unchanged SwiftUI app](../../../../../reference/search-tabs/SearchTabs.swift) ran on two disposable iPad A16 simulators, iPadOS 27.3 (24C64), portrait, light appearance, 820 × 1180 pt at 2×. The host used Xcode 27.3 (27C47) on macOS 27.3.1. The [UI test](../../../../../reference/search-tabs/SearchDragTests.swift) launched a fresh process, tapped Search once, then sent a single continuous synthetic touch at y 54 pt. It pressed Listen at x 303.75, swept right to Places at x 465.25, paused, moved left to Saved at x 383.5 and lifted after another pause. Each simulator received both speeds.

| Time from touch down, ms | Start moving | Reach Places | Reverse | Reach Saved | Lift |
| --- | ---: | ---: | ---: | ---: | ---: |
| Slower | 300 | 620 | 820 | 980 | 1180 |
| Faster | 300 | 460 | 560 | 640 | 740 |

## What moved

The [first comparison](comparison.png) and [repeat](repeat/comparison.png) pair the slower contact on the left with the faster one on the right. Each row shows the page label from the center of the screen alongside the tab bar from that frame. Read downward from rest through maximum width over Listen, leftmost and rightmost measured centers, last Explore, first Saved, narrowest post-commit width and final sample. Each column follows its own clock.

| Run | Speed | Leftmost x | Rightmost x | Last Explore x / width | First Saved, ms | Final x / width |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| First | Slower | 293 | 474 | 383.5 / 107 | 16.7 | 384 / 80 |
| First | Faster | 293.5 | 462 | 390 / 98 | 15.0 | 384 / 80 |
| Repeat | Slower | 293.5 | 474 | 383 / 106 | 18.3 | 384 / 80 |
| Repeat | Faster | 294.5 | 462.5 | 389 / 98 | 16.7 | 384 / 80 |

All geometry is in points. The slower path overshot Places by nearly nine points. On the faster path the lens reversed about three points short of center and was still six points to the right of Saved when the page was about to change. Both paths change speed and dwell together, so this pair cannot isolate their effects.

The [first trace](lens.csv) and [repeat trace](repeat/lens.csv) use the [same side-arc detector](../back/README.md#the-moving-selection-lens) as the return to Listen. Reject pairs narrower than 34 pt, the diameter of the smallest fitted arc, since both sides can lock onto one dark stroke. Both sides resolved in 235/257 and 225/256 frames. Blank cells remain unmeasured. Before that width check, the 1× and 2× scans gave paired fits on 222 and 213 samples. Maximum differences were 1.5 pt in center and 2 pt in width.

## Aligning a replay

Zero is the last frame with the detached Search button. In all 513 retained frames the page crop agreed with its respective resting label, Explore through zero and Saved thereafter, allowing a mean absolute grayscale difference of three levels. The first changed rail sample, measured against the idle crop with a mean absolute difference above 0.5, came 15–45 ms earlier than zero minus the planned duration. Idle gaps before it can exceed a second.

The [turn measurements](turns.csv) and [repeat](repeat/turns.csv) give a separate estimate where the side arcs fade. Within 65 ms on either side of each measured extreme, take the midpoint of the outermost pixels darker than 58 gray levels in the top and bottom seven rows of the rail crop. This shadow estimate leaves the main trace untouched.

| Run | Speed | First changed frame, ms | Leftmost shadow, ms | Rightmost shadow, ms |
| --- | --- | ---: | ---: | ---: |
| First | Slower | −1225.0 | −900.0 | −366.7 |
| First | Faster | −756.7 | −433.3 | −165.0 |
| Repeat | Slower | −1211.7 | −898.3 through −883.3 | −366.7 |
| Repeat | Faster | −755.0 | −433.3 through −416.7 | −166.7 |

For each sample, `fromFirstMs` subtracts the scheduled turn measured from first change. `fromLiftMs` instead uses zero minus the gesture duration as the origin. Across the eight first appearances of these extrema, median absolute differences from the scheduled turns were 25 ms and 10 ms respectively. The latter alignment fits this path more closely. These differences include lens motion and sampling uncertainty. Neither method measures physical input latency. The capture cannot establish exact touch delivery or binding callback times, cancellation behavior, hardware touch fidelity or non-portrait behavior.

## Reproduce

Verify both recordings with Python 3.10+, NumPy and Pillow. The [metadata](gestures.json) and [repeat metadata](repeat/gestures.json) retain the distinct MOV hashes, commanded paths, XCTest results, source frame numbers and presentation timestamps at 600 ticks per second. Each [rail crop](controls.png) spans x 230–820 and y 24–84 pt. Each [page crop](pages.png) spans x 360–460 and y 600–640 pt. Both are grayscale at one pixel per point.

```sh
python3 scripts/check-search-drag.py
```

For a fresh recording, use the [capture prerequisites](../README.md#reproduce) and new output paths. To retain contact through both turns, the disposable UI test target alone uses the private Xcode 27.3 XCTest event path API. Changes in Xcode can break that test bridge. The app and shipped libraries use no part of it.

```sh
scripts/capture-search-tabs iPad-A16 target/search-drag drag
python3 scripts/check-search-drag.py --capture target/search-drag --directory target/search-drag-trace
```
