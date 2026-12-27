# SwiftUI tab selection at release

On December 27, 2026, all four portrait simulator runs passed the [SwiftUI `TabView` XCTest](../../../reference/interaction/TouchTests.swift). The iPhone 17 ran iOS 27.3 and the iPad A16 ran iPadOS 27.3, both build 24C64, with standard motion, transparency and contrast. Each run used 37 contacts, including 28 drags. Light and Dark produced the same final selections on each device.

Across [148 contacts and 4,708 recorded points](tab-turns.json), the first observed change in selection occurred at lift for 112 contacts. The other 36 retained their initial selection. All 148 lift readings agreed with every subsequent sample through at least 400 ms and with the page label reported by XCTest.

| Simulator | Appearance | Contact points | Changes before lift | At lift | After lift |
| --- | --- | ---: | ---: | ---: | ---: |
| iPhone 17 | Light | 1,167 | 0 | 29 | 0 |
| iPhone 17 | Dark | 1,162 | 0 | 29 | 0 |
| iPad A16 | Light | 1,185 | 0 | 27 | 0 |
| iPad A16 | Dark | 1,194 | 0 | 27 | 0 |

The phone received contacts at y = 822 pt and the tablet at y = 54 pt. In `reverse-far`, XCTest dragged 60% of the distance from Destinations toward Map. On iPhone the gesture ended inside Map at x = 144.67 pt. On iPad it ended at x = 351.5 pt, still inside the wider Destinations target that began at 345.25 pt. The tablet kept Destinations through both following forward drags. An unchanged selection alone cannot establish that a drag was ignored.

UIKit grouped some movement points into one delivery. The [fixture](../../../reference/interaction/TouchApp.swift) read the binding at 3,927 of 4,412 movement points, during stationary presses and after lift. Changes between samples remain unverified. Both simulators ran concurrently on one Mac. These results cover selection behavior only. They cannot establish timing, visual fidelity or physical touch behavior.

## Repeat the tab study

From the repository root, run the [touch fixture](../../../scripts/compare-touch) with the iOS 27.3 simulator runtime. The [summarizer](../../../scripts/summary-tabs.py) reads the phone capture first and the tablet capture second.

```sh
phone=$(scripts/compare-touch --tab-turns iPhone | sed -n 's/^Exploratory SwiftUI captures: //p')
tablet=$(scripts/compare-touch --tab-turns iPad | sed -n 's/^Exploratory SwiftUI captures: //p')
python3 scripts/summary-tabs.py "$phone" "$tablet" > target/tab-turns.json
```

The fixture chooses the newest installed eligible runtime. Check each run's `device.txt` and `conditions.json` before comparing results. The number of coalesced samples can vary.
