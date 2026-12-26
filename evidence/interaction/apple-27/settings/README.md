# Settings window on Mac

The mobile simulators cannot host a SwiftUI Settings scene. The Mac library sample exercised the public controls through keyboard, pointer and accessibility actions on macOS 27.3.1 (26C91) at 2× with standard contrast, motion and transparency. These results cover a desktop host. They do not add an iPhone or iPad test.

The [initial 13-state replay](settings.json) passed for both SwiftUI and GPUI in light and dark appearances. It checked repeated opening, profile text, preview visibility, size selection, slider values at 50%, 75% and 100%, closing, search and a second library. The [eight return checkpoints](return.json) also passed. The two library windows kept their respective search results.

| 75% slider position | SwiftUI | GPUI |
| --- | --- | --- |
| Light | [Reference](light-swiftui.png) | [System background](light-gpui.png) |
| Dark | [Reference](dark-swiftui.png) | [Earlier fixed background](dark-before.png) · [System background](dark-gpui.png) |

The [earlier recording](../../library-settings/results.json) on 27.2.1 had a dominant dark body color of (37, 36, 36). On this Mac the new capture gave (30, 30, 31). The fixed color failed the comparison. Letting AppKit draw its own window background matched both appearances without changing the verifier. These are display-profile RGB readings from the captured window. A desktop tint or appearance change can change the readings.

## Typing after a drag

The first GPUI recording moved focus from Profile to the slider. SwiftUI kept the editor active. The [new replay](tracking.json) followed the same 13 states in both appearances with Keyboard Navigation off. A switch click, picker click and slider drag now leave the field focused in both applications. Escape at 75% kept the drag active to 100%. Typing `x` without clicking the field produced `atlasx`. Delete restored `atlas` before reopening Settings. The replay checked both values through Accessibility and checked the window text against the screenshots.

| Held at 75% | SwiftUI | GPUI with the revised focus and rail |
| --- | --- | --- |
| Light | [Field active](light-swiftui-tracking.png) | [Field active](light-gpui-tracking.png) |
| Dark | [Field active](dark-swiftui-tracking.png) | [Field active](dark-gpui-tracking.png) |

The [rail comparison](../slider-geometry/README.md) measures horizontal placement independently. Field lighting, title text and row spacing still differ. The GPUI panel is 1 pt taller. This run did not exercise Full Keyboard Access, physical touch or VoiceOver speech.

To repeat, leave the sample windows uncovered and run each command separately on a 2× Mac with Accessibility and Screen Recording access.

```sh
scripts/compare-library --settings
scripts/compare-library --settings-return
```
