# Moving a stepper during a press

A layout change could carry a pressed arrow onto its new face. Moving the control back and dragging over it could even restart the old repeat. The [fix](../../../crates/glassloom/src/stepper.rs) cancels ownership as soon as the painted face changes. A change to touch padding also cancels an active touch while leaving a mouse press alone.

## What changed on Mac

The hidden Metal inspector moved a public stepper by 32 pt, compared its interior to the resting frame, restored the layout and let the run loop advance for 720 ms. Mouse trials included dragging back over the original arrow. A stale lift and a new increment followed. Inputs were simulated on macOS 27.3.1 in Dark appearance at 2×. The repeat timer ran on the live event loop.

| Scenario | Value when moved | Old value after lift | Fixed value after lift | Next increment |
| --- | ---: | ---: | ---: | ---: |
| Mouse up arrow | 6 | 9 | 6 | 7 |
| Mouse down arrow | 4 | 1 | 4 | 5 |
| Touch before commit | 5 | 5 | 5 | 6 |
| Touch across the seam | 5 | 5 | 5 | 6 |
| Touch after first repeat | 6 | 6 | 6 | 7 |

All five originally retained a highlight on the first moved frame. The [observations](results.json) include event order, callbacks, elapsed time and the failed assertions. Compare the [old](old-mouse-down-relocate-relocated.png) and [fixed](new-mouse-down-relocate-relocated.png) frames. The three runs use the same inspector cases with the control at `67d83d6c3`, the cancellation fix at `107878295`, then [path reuse](../../performance/stepper-arrows/README.md). The result rose from 26 to 31 passing scenarios across 2,230 checks.

Each [frame record](frames.jsonl) lists the scenario, stage, SHA-256 of the fixed and optimized PNGs and each frame’s two quad counts. All 238 pairs matched byte for byte. The inspector counted 1,103 quads after optimization, down from 1,508. These are scene primitives, not a measurement of GPU time.

The separate [SwiftUI comparison](swiftui.json) passed 14 states per appearance, including accessibility and timed repeat, with worst face mean absolute error of 1.218 in Light and 1.895 in Dark on a 0–255 scale. It does not test moving SwiftUI during a press. See also the [Linux window resize](../stepper-linux-move/README.md).

## Recheck

```sh
python3 -m unittest scripts.test_inspect_macos.Inspection.test_stepper_relocation
python3 scripts/inspect-macos.py suite native/stepper --capture frames --jobs 3 > target/stepper-report.json
python3 scripts/inspect-macos.py query native/stepper --scenario mouse-down-relocate --timeline --report target/stepper-report.json
scripts/compare-stepper
```

Only the first command runs offline. It checks the stored observations, selected PNGs, digest pairs and SwiftUI summary. The other commands require a logged-in Mac and a prepared checkout.
