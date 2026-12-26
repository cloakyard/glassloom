# Recoil after a slider stroke

The [original study](../slider-strokes/README.md) found the largest width errors after the pointer stopped. The revised [slider thumb](../../../../crates/glassloom/src/slider.rs) scales both stretch and recoil by 0.060 pt per point of recent motion, capped at 2.7 pt. Stretch uses signed travel. Recoil uses total travel, so reversing direction can cancel the stretch while retaining a rebound. After the pointer stops, the thumb reaches its narrowest shape at 170 ms, starts widening again at 210 ms and settles at 380 ms. The original recovery ran from 190 to 361 ms.

## Controlled strokes

We used scripted mouse commands in light and dark appearances on macOS 27.3.1 (26C91), with 2× ScreenCaptureKit recordings and standard motion, contrast and transparency. Each build had its own SwiftUI reference in this study. The table reports mean absolute width error across 28 strokes per Metal schedule. The [measurements](strokes/results.json) cover both directions and seven speed and distance combinations.

| Window after last drag command | Three drawables, original → revised | Two drawables, original → revised |
| --- | ---: | ---: |
| 0–120 ms | 0.475 → 0.509 pt | 0.493 → 0.516 pt |
| 120–360 ms | 0.587 → 0.364 pt | 0.578 → 0.360 pt |

In the later window 25 of 28 strokes came closer to SwiftUI on each schedule. The slowest strokes showed little change. The earlier window got slightly worse. Pixel rounding, rim opacity and differences in event delivery can all affect these measurements.

## Independent recordings

The following studies alternated launch order and shared one SwiftUI reference between the two builds in each group. Each schedule ran in both appearances twice. The [re-grip study](regrip/results.json) covered six interruptions per group. The first comparison uses the shorter actual gap between release and the next press. The remaining windows start at the corresponding command in each recording.

| Mean absolute width error | Three drawables, original → revised | Two drawables, original → revised |
| --- | ---: | ---: |
| Release to next press | 0.588 → 0.440 pt | 0.550 → 0.413 pt |
| First 220 ms after pressing again | 0.479 → 0.468 pt | 0.551 → 0.571 pt |
| First 220 ms after stationary release | 0.281 → 0.293 pt | 0.295 → 0.271 pt |

All eight groups improved between release and the next press, mainly when releasing 230 ms after the final move. After pressing again the results were mixed. In the final dark two-drawable group, the 50 ms pause was followed by a 91.7 ms gap before the revised thumb was pressed again, versus 85.1 ms originally. Width error on that catch increased from 0.329 to 0.949 pt.

The first light three-drawable [original recording](interrupted/regrip/first/light/before/timeline.json) had a 443 ms gap between visible frames across the third catch. The verifier rejected the incomplete recovery. We preserved the interrupted group and repeated all three windows in the same order. Only the repeat enters the table.

A [separate comparison](paired/results.json) used two drawables throughout. We measured [width while held](holdout.json) after the slow drag, fast drag and reversal in each continuous run and on all eight drags in each stepped run. We excluded movements interrupted by an immediate reversal or release because they had no uninterrupted 360 ms hold. Each leg has equal weight. Within a leg we weight each frame by how long it remained visible.

| Mean absolute width error | 0–120 ms, original → revised | 120–360 ms, original → revised | Closer during recoil |
| --- | ---: | ---: | ---: |
| Continuous | 0.795 → 0.802 pt | 0.433 → 0.426 pt | 5 of 12 |
| Stepped | 0.658 → 0.611 pt | 0.555 → 0.249 pt | 32 of 32 |

**Continuous reversals still lagged.** The original travel test samples the thumb center at 20 points on each fast, outward and reverse leg. Its mean error rose from 5.546 to 5.981 pt across continuous runs, with all four groups worse. Most of the difference came on the reverse leg, from 7.10 to 8.32 pt. On that leg, the mean delay from a command to the visible half-step rose from 23.8 to 25.2 ms, compared with 13.7 ms in SwiftUI. The change leaves center interpolation and input handling untouched. These recordings cannot establish why the timing shifted. The separate stepped travel score improved from 4.393 to 4.089 pt.

These recordings cover mouse input on one Mac. Physical touch, different refresh rates and other renderers need separate checks.

## Reproduce

Run from the repository root with Python, NumPy and Pillow. The held-drag comparison reuses the archived frames without altering the original travel grades.

```sh
r=evidence/interaction/apple-27/slider-recoil
scripts/compare-slider-strokes --check-recorded "$r/../slider-strokes"
scripts/compare-slider-strokes --check-recorded "$r/strokes"
scripts/compare-slider-pacing --regrip --check-recorded "$r/regrip"
scripts/compare-slider-pacing --check-recorded "$r/paired"
scripts/compare-slider-strokes --holdout "$r/paired"
```

For a fresh comparison build the original probe at `b952a3f7` and the revised probe at `c09d4ba9`. Keep the two binaries in separate paths. Supply each path to `scripts/compare-slider-strokes --probe PATH` and both paths to `scripts/compare-slider-pacing --probes ORIGINAL REVISED`. Repeat the paired command with `--regrip`.
