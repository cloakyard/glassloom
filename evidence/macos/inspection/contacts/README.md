# Slider, switch and button interactions

All **11 scenarios passed 922 checks across 95 frames** in the [recorded run](replays.json). The [earlier 36 scenarios](../controls/README.md) ran alongside these cases. At `6cdeafdbc`, the [47-scenario catalog](../../../performance/macos-inspection/README.md#running-scenarios-in-parallel) used one executable and passed 3,117 checks across 340 frames.

The hidden Metal window ran on an Apple M2 Max with macOS 27.3.1 on December 27, 2026. The viewport measured 360 × 200 pt at 2×, in Light appearance with standard transparency, contrast and motion. The inspector used simulated activation, mouse events and direct contact samples. GPUI received these samples through its macOS gesture recognizer. Each case ran in a separate process with up to four active at once. The [report](replays.json) records the source and executable hashes for the full run and for each original failure.

## What a single final screenshot would miss

| Input | Before | After |
| --- | --- | --- |
| Press the slider at 50. Without a release, press again at 25 and hold. | [The thumb stayed at 50](images/strength-restart-inside-before-second-hold.png) until release. | [The second press moved the thumb to 25](images/strength-restart-inside-after-second-hold.png) and sent one change. |
| Press Soundings. Before the next paint, move without the button down and release over the same target. | [The action fired](images/command-lost-burst-before-lost.png) despite cancellation. | [The count stayed at zero](images/command-lost-burst-after-lost.png). The next click sent one action. |

Each pair uses identical inputs and starting pixels. In the slider case the final value was 25 in both runs. A second press outside the slider also left the original value intact, including before the fix. The controls now read the active press during event handling so a missed release cannot keep the earlier edit alive.

## Direct contact

- The stepped slider crossed 75, reached 100, then reversed or rolled back to 50. The [held thumb](images/strength-restart-inside-before-second-hold.png) measured 27 × 22 pt. Moving beyond the rail held its center at 310 pt while the [lens compressed](images/strength-touch-far-preview.png) to about 24.3 × 23.1 pt. The retry reached 25.
- The switch [grew to 52 × 32 pt](images/soundings-touch-on-hold.png) during the hold. The lens [moved toward On](images/soundings-touch-retry-preview.png) with the host still Off. Cancellation returned to Off without a callback. A second drag to On committed once at release.
- In both retry cases, the first contact cancelled and the entire image returned to the initial pixels before the second contact. These checks exercise new gestures after cancellation. Catching the thumb during recoil requires a separate test.

The [SwiftUI study](../slider-switch.md) observed changes after lift on a continuous iOS and iPadOS slider. This desktop example uses a stepped range and different geometry. The SwiftUI switch retained its earlier binding at the up event and had changed at the later probe. Glassloom committed at release. Matching the physical input, size, optics and delivery times remains open.

## Repeat

From the repository root, follow the [Mac setup](../../../../docs/agent-inspection.md#inspect-native-controls-on-macos). Inspect the `results` array in catalog order. Each checkpoint has an input and host value. Match its stage to the corresponding PNG in `artifacts`.

```sh
python3 scripts/inspect-macos.py suite --jobs 4 --capture frames > target/native-suite.json
python3 scripts/inspect-macos.py run native/strength --scenario restart-inside --capture frames
python3 scripts/inspect-macos.py run native/command --scenario lost-burst --capture frames
```

On any platform, run `python3 scripts/check-inspect-captures.py` with Python 3.11 or newer. It checks the two saved control studies, including the original failures, image hashes, rollback and successful retries.
