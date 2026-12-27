# Interrupted checkbox and picker presses

The [six replays](replays.json) passed **264 checks across 27 frames** after the fixes. Three cases previously triggered a change from a cancelled press. All three now send zero callbacks on cancellation and exactly one on the next click.

The hidden GPUI window ran on December 27, 2026 with macOS 27.3.1, Apple M2 Max, Metal, Light appearance and standard motion, contrast and transparency. The viewport measured 360 × 200 pt at 2×. The driver simulated activation, mouse and keyboard events and direct contact with the checkbox label. These checks cover the desktop renderer and its input handlers. Physical touch, assistive input and visual parity with SwiftUI require separate tests.

## Why the order matters

Each interrupted sequence delivers all events before the next paint. The checkbox records which downs it handled, so a missed hit cannot explain an unchanged value.

| Input between paints | Before | After |
| --- | --- | --- |
| Press the checkbox, move without a held button and release over the mark | [Checked, one change](images/check-lost-burst-before-lost.png) | [Unchecked, zero changes](images/check-lost-burst-after-lost.png) |
| Press the checkbox, press the background and release over the mark | [Checked, one change](images/check-lost-burst-before-lost.png) | [Unchecked, zero changes](images/check-lost-burst-after-lost.png) |
| Press Far, press the background and release over Far | [Far selected](images/range-restart-outside-before-lost.png) | [Near retained](images/range-restart-outside-after-lost.png) |

The two checkbox cases produce identical images at this point. The input records distinguish them. Buttons and checkboxes now share press tracking. A new mouse press also clears an earlier mouse selection in the segmented picker. The [previous study](../contacts/README.md) covers button and slider interruptions.

The other three scenarios check a click on the checkbox, toggling with Space twice and tapping the visible label. Each replay compares the mark, label and callback counter separately. The checkbox uses a flat face, so the test also rejects any unexpected glass lens.

## Reproduce

Follow the [native setup](../../../../docs/agent-inspection.md#inspect-native-controls-on-macos) on Mac. Inspect the `lost` checkpoint before the new press and compare the value and callback count after release.

```sh
python3 scripts/inspect-macos.py suite native/check --capture frames
python3 scripts/inspect-macos.py run native/range --scenario restart-outside --capture frames
```

On any platform, use `python3 scripts/check-inspect-captures.py` to verify the archived checks and PNGs. The archive keeps the original source and build fingerprints with each failure.
