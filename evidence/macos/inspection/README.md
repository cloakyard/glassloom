# Hidden GPUI controls and SwiftUI touch references

The [checkbox and picker study](selection/README.md) covers three interrupted presses across six mouse, keyboard and direct contact scenarios.

The [11 slider, switch and button cases](contacts/README.md) add direct slider and switch gestures and reproduce two lost mouse presses. The [iPhone and iPad recordings](slider-switch.md) track the corresponding SwiftUI values through lift and follow-up samples.

The [expanded native study](controls/README.md) covers seven scenes and documents two failed interactions before their fixes. The [SwiftUI tab study](tab-turns.md) follows selection through lift on iPhone and iPad.

## Initial slider and switch captures

On December 27, 2026, the [0.3 inspector](../../../docs/agent-inspection.md#inspect-native-controls-on-macos) at `153623e47` ran five scenarios on an Apple M2 Max, macOS 27.3.1 and Metal. All **272 checks across 36 frames** passed. These [receipts](replays.json) retain the original settings, source and binary hashes, callback counts, draw times, geometry and image hashes. Identical PNGs share a repository path.

| Input | What the host observed | Frames |
| --- | --- | --- |
| Move focus and press Right | Glass strength changed once from 50 to 55. The panel followed the new strength. | [Start](step-right-initial.png) · [Focus](step-right-focus.png) · [55](step-right-final.png) |
| Drag beyond the rail and return | The slider reached 100, returned to 50 and restored the starting image. | [Hold](drag-return-hold.png) · [End](drag-return-stretch.png) · [Return](drag-return-return.png) |
| Drag the switch right | The thumb moved during preview. Only release changed the host to on. | [Hold](drag-on-hold.png) · [Preview](drag-on-preview.png) · [On](drag-on-final.png) |
| Reverse the switch before release | The preview crossed back to the left. The host stayed off. | [Right](drag-reverse-preview.png) · [Left](drag-reverse-return.png) · [Settled](drag-on-initial.png) |
| Deactivate during the right preview | Releasing while inactive caused no callback. The starting image returned after reactivation. | [Inactive](deactivate-deactivate.png) · [Release](deactivate-release.png) · [Reactivate](deactivate-reactivate.png) |

The hidden AppKit window stayed non-key. GPUI received simulated activation, keyboard and mouse events. The 360 × 200 pt scenes used 2× scale, Light appearance, standard contrast, transparency and motion. Tests use wall-clock holds with a fresh draw at each checkpoint. Exact timing and optical agreement during the gaps, visible window focus, input devices, accessibility and presentation remain unverified.

## SwiftUI references

The [XCTest fixture](../../../reference/interaction/TouchTests.swift) ran again on the iPhone 17 and iPad A16 simulators using Xcode 27.3 (27C47) and iOS and iPadOS 27.3 (24C64). The [four runs](swiftui.json) passed all six gestures each, recording 750 contact samples. Standard and reduced motion used portrait orientation, a uniform background, standard contrast and transparency. First motion occurred 650–667 ms after contact. The time from last motion to lift ranged from 483 to 533 ms.

The picker reached Far, the slider moved from 25 into the 70–79 range, and the switch turned on and back off. The button's longer excursion still activated on the phone and cancelled on the tablet. Both settings reproduced the [earlier sampled widths](../../interaction/apple-27/touch-0.3/README.md).

| Held width in points | iPhone standard | iPhone reduced | iPad standard | iPad reduced |
| --- | ---: | ---: | ---: | ---: |
| Slider | 57 | 35.67 | 57.5 | 35.5 |
| Switch moving on | 59.33 | 37 | 58 | 36.5 |

These widths come from video samples. The standard switch measurement follows the rim and the reduced measurement follows the white core. The Mac inspector reads scene geometry in different fixtures with different inputs. Directly subtracting the two measurements would mix optical and layout boundaries. No component or release check was closed on that basis.

## Repeat

From the repository root, follow the [Mac setup](../../../docs/agent-inspection.md#inspect-native-controls-on-macos) and [touch fixture setup](../../../docs/integration.md#compare-tab-motion-on-mac).

```sh
python3 -m unittest scripts.test_inspect_macos scripts.test_touch_motion scripts.test_touch_rims
GLASS_IOS_DEVICE_TYPE=com.apple.CoreSimulator.SimDeviceType.iPhone-17 scripts/compare-touch
GLASS_IOS_DEVICE_TYPE=com.apple.CoreSimulator.SimDeviceType.iPad-A16 scripts/compare-touch
```
