# Native interaction replays for Glassloom 0.3

All **36 scenarios across seven scenes** passed 2,195 checks in 245 frames. The [archive](replays.json) includes both original failures, the inputs at each step, callback counts, region comparisons and lens bounds. Each checkpoint links to its PNG. Identical images share one file.

On December 27, 2026, the inspector at `70fddd742` used a hidden 360 × 200 pt window at 2× on an Apple M2 Max with macOS 27.3.1 and Metal. The run used Light appearance and standard motion, contrast and transparency. All 36 replays share a single source fingerprint and executable. GPUI received simulated activation, keys, mouse events, wheel input and direct contact samples. The [contact bridge](../../../../reference/inspection/contact.patch) uses GPUI’s macOS gesture recognizer and rendered hit targets.

## Two unintended selections

| Interaction | Before | After |
| --- | --- | --- |
| Press Near. Lose the mouse button, drag and release over Far before the next paint. | [Far selected](images/range-lost-button-before-final.png) with one callback | [Near retained](images/range-lost-button-after-final.png) with zero callbacks |
| Press Map. Move without a held mouse button, then release over Map. | [Map selected](images/views-lost-button-before-final.png) with one callback | [Today retained](images/views-lost-button-after-final.png) with zero callbacks |

The two pairs start with identical pixels and use the same inputs through release. The earlier traces came from the development inspector before the picker and navigation fixes. The tab case now captures the landing at 720 ms and the next paint 16 ms later. The earlier run had one 500 ms wait. Each case now checks for a visible response on press so a missed hit cannot pass as a cancellation.

The [flat tab border](images/tabs-edge-click-press.png) and grouped tab border accept mouse clicks across the full button box. The gap between grouped tabs stays inactive. The lens and direct contact bounds retain their original insets.

## Reading the motion samples

- [Pressing Soundings](images/command-touch-tap-hold.png) expanded the button from 92 to about 108 pt. The callback count stayed at zero until lift. The button returned to 92 pt.
- During a [drag to Notes](images/views-touch-far-preview.png), Today stayed visible until [release](images/views-touch-far-release.png). Reversing or cancelling the same gesture produced no selection change. The [SwiftUI tab study](../tab-turns.md) checks release behavior independently on iPhone and iPad.
- [Starting a pan](images/scroll-touch-scroll-pan.png) cancelled a button press. The backdrop moved 24 then [48 pt](images/scroll-touch-scroll-travel.png) beneath a stationary 192 × 56 pt panel at (84, 20). The next tap activated exactly once, including after a cancelled pan.
- The remaining cases include slider and switch reversals, lost activation, keyboard navigation, a second contact interrupting a press and a wheel reversal. See the [scenario table](../../../../docs/agent-inspection.md#inspect-native-controls-on-macos) for each command.

Across all 14 tab scenarios, the page and callback count remained stable between the landing and final paints. The [landing](images/tabs-lost-button-landing.png) can still lack the resting shadow. On the [next paint](images/tabs-lost-button-final.png), Today has its shadow back and Map shows hover feedback because the pointer remained there. A full image comparison with the initial state would count that hover as an error.

The samples leave gaps between paints. They cannot establish continuous motion, physical input behavior, VoiceOver output, presentation timing or optical parity. Use the [separate performance study](../../../performance/macos-inspection/README.md) for command latency.

## Reproduce

Verify the saved files from the checkout on any platform with Python 3.11 or newer.

```sh
python3 scripts/check-inspect-captures.py
```

In a logged-in Mac Metal session, run the two regressions or exercise every scene with the [native setup](../../../../docs/agent-inspection.md#inspect-native-controls-on-macos).

```sh
python3 scripts/inspect-macos.py run native/range --scenario lost-button --capture frames
python3 scripts/inspect-macos.py run native/views --scenario lost-button --capture frames
python3 -m unittest scripts.test_inspect_macos
```
