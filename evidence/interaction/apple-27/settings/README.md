# Settings window on Mac

The mobile simulators cannot host a SwiftUI Settings scene. The Mac library sample exercised the public controls through keyboard, pointer and accessibility actions on macOS 27.3.1 (26C91) at 2× with standard contrast, motion and transparency. These results cover a desktop host. They do not add an iPhone or iPad test.

The [13-state replay](settings.json) passed for both SwiftUI and GPUI in light and dark appearances. It checked repeated opening, profile text, preview visibility, size selection, slider values at 50%, 75% and 100%, closing, search and a second library. The [eight return checkpoints](return.json) also passed. The two library windows kept their respective search results.

| 75% slider position | SwiftUI | GPUI |
| --- | --- | --- |
| Light | [Reference](light-swiftui.png) | [System background](light-gpui.png) |
| Dark | [Reference](dark-swiftui.png) | [Earlier fixed background](dark-before.png) · [System background](dark-gpui.png) |

The [earlier recording](../../library-settings/results.json) on 27.2.1 had a dominant dark body color of (37, 36, 36). On this Mac the new capture gave (30, 30, 31). The fixed color failed the comparison. Letting AppKit draw its own window background matched both appearances without changing the verifier. These are display-profile RGB readings from the captured window. A desktop tint or appearance change can change the readings.

The SwiftUI profile field retained focus during the drag. GPUI moved focus to the slider. Slider insets, field lighting, title text and row spacing still differ. The Mac panel heights differed by 1 pt. These runs did not test physical input or VoiceOver speech.

To repeat, leave the sample windows uncovered and run each command separately on a 2× Mac with Accessibility and Screen Recording access.

```sh
scripts/compare-library --settings
scripts/compare-library --settings-return
```
