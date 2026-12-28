# Player motion on the Apple GPU

The 0.3 Web inspector replayed five gestures on an M2 Max running macOS 27.3.1. Chromium 161.0.8219.4 confirmed that the configured WebGPU canvas used Apple Metal 3 with no fallback adapter. The player ran in a 390 × 520 CSS viewport at 2× scale. All runs used the same build, light appearance and standard motion.

**All 2,796 checks passed** across 30 runs. The virtual clocks produced 5,967 ticks. The measurements below compare the 60 Hz trajectory with every second sample at 120 Hz. Each clock separately checked every tick against the two other backgrounds. The face geometry, lift, value and lens geometry agreed at all **663 shared times**, including 457 with an active lens, to the recorded precision of 0.001. The intermediate ticks at 120 Hz can expose a peak between two 60 Hz samples.

| Gesture | 60 Hz | 120 Hz | Shared ticks | With lens | Settle after release in virtual ms, 60 / 120 |
| --- | --- | --- | ---: | ---: | ---: |
| Slider stretch and return | [Report](stretch-return-60.json) | [Report](stretch-return-120.json) | 132 | 86 | 566.7 / 558.3 |
| Slider re-grip | [Report](regrip-60.json) | [Report](regrip-120.json) | 105 | 45 | 16.7 / 8.3 |
| Switch drag | [Report](drag-on-60.json) | [Report](drag-on-120.json) | 129 | 79 | 283.3 / 275 |
| Switch cancellation | [Report](drag-cancel-60.json) | [Report](drag-cancel-120.json) | 129 | 79 | 400 / 400 |
| Button press and exit | [Report](press-exit-60.json) | [Report](press-exit-120.json) | 168 | 168 | 150 / 150 |

The target is a control's stable input rectangle. The face is its moving visual shape. The lens is the geometry requested by the material during rendering. On the slider at 120 Hz, width increased by 23.519 CSS px and settled 558.333 simulated ms after release on each backdrop. The inspector compares the commanded lens to the measured face. Separate pixel comparisons against SwiftUI are still necessary to assess refraction and fidelity.

## Three rapid taps

On December 29 we added a sixth gesture on the same machine and hardware adapter. Both [60 Hz](triple-tap-60.json) and [120 Hz](triple-tap-120.json) runs passed all 267 checks each. The control and lens agreed at all 66 shared timestamps, and each rate matched across light, dark and detailed backgrounds.

The Play button uses the contact times of the sixth burst in the [iPhone 17 Soundings recording](../../../interaction/apple-27/buttons/retaps/phone-light.json). Both release and press pairs fit between display ticks at either rate. The 118 px face reached 118.464, 118.979 and 126.055 CSS px at the last shared tick of each press, then compressed to 116.856 px at 400 ms and returned to rest. The buttons have different resting widths. This replay checks continuity of feedback. The [separate SwiftUI comparison](../../../interaction/apple-27/buttons/retaps/december-29/README.md) measures width error.

## Timing limits

The largest p95 browser callback interval was 17.8 ms for the three taps and 17.6 ms for the first five gestures. In the original five, three intervals exceeded twice the median of their respective runs, including 138.2 ms on the light button. Other checks ran concurrently. We retained all samples and repeated these three 60 Hz scenarios with fewer concurrent tasks. The longest intervals in the [button](repeat/press-exit-60.json), [switch drag](repeat/drag-on-60.json) and [cancellation](repeat/drag-cancel-60.json) repeats were 17.7, 17.7 and 34.5 ms respectively. The repeat trajectories matched the originals. The cause of the scheduling gaps remains open.

The clock advances the synthetic input and control animation. Browser callback intervals exclude screenshot pauses. They do not establish physical refresh rate, displayed frame intervals, GPU execution time or a performance advantage over SwiftUI.

## Reproduce

Follow the [inspector setup](../../../../docs/agent-inspection.md#first-replay) and run the following commands at the repository root. Use a machine with hardware WebGPU. The inspector verifies the adapter bound to the active surface.

```sh
set -e
mkdir -p target/inspect
for pair in position:stretch-return position:regrip repeat:drag-on repeat:drag-cancel play:press-exit play:triple-tap; do
  scene=player/${pair%:*}
  scenario=${pair#*:}
  for hz in 60 120; do
    node site/scripts/inspect.mjs matrix "$scene" --scenario "$scenario" \
      --adapter hardware --hz "$hz" --capture frames > "target/inspect/$scenario-$hz.json"
  done
  node site/scripts/compare-motion.mjs "target/inspect/$scenario-60.json" "target/inspect/$scenario-120.json"
done
node site/scripts/view-motion.mjs target/inspect/stretch-return-120.json target/inspect/slider-motion.html
```

Recheck the archived pairs without starting a browser.

```sh
set -e
folder=evidence/web/inspection/matrix
for gesture in stretch-return regrip drag-on drag-cancel press-exit triple-tap; do
  node site/scripts/compare-motion.mjs "$folder/$gesture-60.json" "$folder/$gesture-120.json"
done
```

The archive retains the measured data and hashes of all 246 checkpoint PNGs from the main runs. Each hash was verified before replacing local artifact paths with `frameDigests`. To view screenshots, use the [offline motion viewer](../../../../docs/agent-protocol.md#measure-a-gesture) on a fresh local run with its original frames.
