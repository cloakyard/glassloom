# Interrupting a moving slider

[Replay data and images](replays.json) · December 27, 2026 · macOS 27.3.1 · Apple M2 Max · 2× · Light appearance · standard motion, transparency and contrast.

The [timeline fixture](../../../../reference/inspection/timeline.rs) sent synthetic contacts through GPUI’s macOS recognizer and rendered the Rust slider into a hidden Metal window. The ten cases passed 832 checks over 89 frames. Identical images share one of 67 PNGs. Across all frames the measured thumb center was within 0.209 pt of the position calculated from the binding.

## Grip and release

The thumb starts at 50% on a 252 pt rail. The `pickup` contact starts 4 pt right of center. A 33 pt drag moves the [thumb by 23 pt](images/pickup-drag.png), leaving 10 pt for pickup. The next 10 pt move takes 33 ms and shares its timestamp with lift. The thumb [continues after lift](images/pickup-glide.png) and [lands](images/pickup-final.png) 20 pt farther along. In `pickup-return` the contact returns to the original grip before lift. The value returns to exactly 50% and the final image matches the initial image.

## Taking over after a frame

Eight cases interrupt a quick release after the first glide frame publishes its value. The two preceding drag samples moved the thumb by 33 pt and 10 pt. The inspector waited at least 100 ms after lift. It checked the new interaction immediately, advanced the frame queue again after 16 ms and checked the resting state after another 500 ms. Each edit had exactly one start and one end. The second grip opened a separate edit on its first drag.

| Interruption | Published value | Final value | Value callbacks |
| --- | ---: | ---: | ---: |
| Grip, drag to center, cancel | 72.040% | 72.040% | 5 |
| Right arrow | 72.125% | 73.125% | 4 |
| Host sets 25% | 72.032% | 25% | 3 |
| Escape | 72.031% | 50% | 4 |
| Disable | 72.050% | 72.050% | 3 |
| Shorten rail to 180 pt | 72.005% | 72.005% | 3 |
| Deactivate, then reactivate | 72.030% | 72.030% | 3 |
| Enable Reduce Motion on the slider | 72.061% | 72.061% | 3 |

Compare the [published thumb](images/glide-regrip-glide.png), [second drag](images/glide-regrip-drag-again.png) and [cancelled edit](images/glide-regrip-final.png). The second grip uses the nearest whole point to the displayed center. Cancellation restores the exact published fraction. The [shorter rail](images/glide-resize-handoff.png) preserves its fraction while changing the thumb position.

## Verify the recording

Each checkpoint has an `expected` object beside the observed `value`, cumulative `changes`, `edits`, `railPt` and `capCenterPt`. For `glide` the [benchmark](../../../../scripts/measure-inspect-suite.py) bounds travel using the 350 ms spring and the elapsed time from dispatch to sampling. The remaining checks use the published fraction for that run. The final callback counts include the original drag.

The [pixel check](../../../../reference/inspection/main.rs) takes the midpoint of the thumb’s visible span 6 pt above the rail, away from the keyboard ring. It allows 0.75 pt for pixel rounding. The exporter independently decoded all 89 frame references and checked 18 final cap regions. The portable checker verifies the saved readings, event order, callback histories, predictions, PNG hashes and dimensions.

```sh
python3 scripts/check-inspect-captures.py evidence/macos/inspection/handoff/replays.json
```

To repeat the native run on a logged-in Mac with Metal and standard motion, use `python3 scripts/inspect-macos.py suite native/timeline --capture frames`. The suite includes the [16 earlier cases](../momentum/README.md#hidden-metal-control). Intermediate positions vary with the sample clock.

The [SwiftUI simulator readings](README.md) use different strokes. This recording exercises synthetic input, simulated activation and explicit display callbacks. It cannot establish physical input latency, displayed frame rate or a visual match to SwiftUI.
