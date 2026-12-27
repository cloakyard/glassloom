# Short switch drags on either side of center

**All 12 inward drags toggled the SwiftUI switch without crossing center.** The binding held its starting value through 84 delivered moves and all 12 up readings. The first follow-up showed the opposite value in every case. The later accessibility reading agreed. No reset taps were needed.

December 27, 2026 · Xcode 27.3 (27C47) · iPhone 17 on iOS 27.3 and iPad A16 on iPadOS 27.3 (24C64). The simulators ran concurrently in portrait, Light appearance, with standard motion, transparency and contrast.

The isolated [XCTest](TouchTests.swift) used the [centered SwiftUI switch](../../../../../reference/interaction/Controls.swift). It requested grips 12 pt to either side, 500 ms holds before and after travel, and 80 pt/s. The order was 9, 10 and 8 pt, right then left at each distance. The [logged distances](observations.json) matched every request. The final recorded move preceded lift by 499.1–516.7 ms.

| Actual travel | Result on both devices | iPhone start → end (pt) | iPad start → end (pt) | Follow-up ms, iPhone / iPad |
| ---: | --- | ---: | ---: | ---: |
| +9 | Off → On | −11.67 → −2.67 | −12 → −3 | 106.4 / 127.2 |
| −9 | On → Off | +12.33 → +3.33 | +12 → +3 | 109.9 / 107.6 |
| +10 | Off → On | −11.67 → −1.67 | −12 → −2 | 103.7 / 103.8 |
| −10 | On → Off | +12.33 → +2.33 | +12 → +2 | 103.4 / 107.3 |
| +8 | Off → On | −11.67 → −3.67 | −12 → −4 | 105.1 / 107.3 |
| −8 | On → Off | +12.33 → +4.33 | +12 → +4 | 104.5 / 110.1 |

Coordinates are relative to the window midpoint. No logged position crossed it, including 24 coalesced positions without separate binding readings. The [fixture](../../../../../reference/interaction/TouchApp.swift) reads the binding after UIKit dispatch. Follow-up time starts just after the up marker update. The test also reads the switch’s accessibility value after a 650 ms wait.

This extends the [earlier short drag](../controls.md) to both directions. The [9 pt Glassloom comparison](../midpoint/README.md) checks how each direction resolves a gripped thumb reaching the exact midpoint. The [10 pt comparison](../switch/README.md) also checks a reversal before lift. The observations do not reveal SwiftUI’s recognizer, a precise threshold, callback count, commit instant, display latency or physical-device behavior. There was one trial per path and device. Outward motion, longer distances, reversal and cancellation remain untested here.

## Repeat

From the repository root on macOS with Xcode, XcodeGen, the iOS 27.3 simulator runtime and Python 3.9 or newer, use a fresh folder. The [runner](../../../../../scripts/compare-switch-boundary.py) creates a temporary device and build directory per target, saves the event logs and removes its two devices.

```sh
python3 scripts/compare-switch-boundary.py --capture target/switch-study > switch-results.json
python3 scripts/compare-switch-boundary.py target/switch-study | cmp - switch-results.json
```
