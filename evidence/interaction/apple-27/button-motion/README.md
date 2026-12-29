# A moving backdrop under a stationary button

The largest optical difference is in the inner 2 pt of the capsule. The straight edges run darker than SwiftUI while the rounded ends run brighter. In both captures, Glassloom's window stream also lagged SwiftUI in the dark 120 Hz sweep. Keep both findings open for 0.3.

The [subsequent shader replay](rolloff/README.md) reduced the rim difference at the same 1,387 positions. The timing below still describes the original live capture.

## Registration and input

On December 29, 2026 an Apple M2 Max running macOS 27.3.1 (26C91) and Xcode 27.3 (27C47) recorded SwiftUI and the Glassloom Metal layer in separate focused 2× windows. Each of eight processes handled local wheel events at a requested 60 or 120 Hz. Each event moved the striped chart by one point beneath a fixed 92 × 28 pt button. The release probe at `728c1cd46` had SHA-256 `4cfa0ef9e7a9673f798e20ec7f6cfd060695fd9f5fae9bd2fd427646e723a146`. Other work was running on this Mac. These are individual trials with different system load.

The [analysis](../../../../scripts/verify-button-motion.py) registers each 224 × 80 px crop against the exposed chart outside the button. The first frame at each visible offset counts once. The comparison pairs the same offset in both streams, regardless of arrival time. Only adjacent pairs one point apart contribute to changes. Frames after the first restart event stay out of the sweep. The [presentation check](results.json) verifies recorded endpoints, timelines and drawable order separately.

## Fidelity in motion

Values below are mean absolute differences per RGB channel on a 0–255 scale. Each entry gives the error at matched positions and the error in the change from one position to the next. Face samples exclude glyphs using both apps' enabled and disabled captures. Rim and exterior each span 2 pt on their respective side of the ideal capsule. The exterior includes the shadow and background.

| Appearance and requested rate | Matched positions | Adjacent pairs | Face / change | Rim / change | Exterior / change |
| --- | ---: | ---: | ---: | ---: | ---: |
| Light 60 Hz | 380 | 375 | 6.485 / 2.197 | 10.221 / 4.095 | 2.143 / 0.492 |
| Light 120 Hz | 322 | 263 | 6.474 / 2.151 | 10.229 / 4.062 | 2.141 / 0.492 |
| Dark 60 Hz | 377 | 369 | 3.252 / 1.868 | 9.035 / 3.726 | 1.379 / 0.328 |
| Dark 120 Hz | 308 | 245 | 3.210 / 1.865 | 8.989 / 3.668 | 1.378 / 0.323 |

The signed difference is Glassloom minus SwiftUI. Across [these sweeps](motion.json) the straight upper and lower strips average −6.85 to −4.44, while the rounded ends average +1.21 to +4.69. The [December 27 recording](earlier.json) shows the same sign in each region. Compare edge coverage and specular response separately on held-out photos before changing the shared material. This comparison cannot isolate a particular shader term. It covers neither pressing the button nor moving the button itself.

## Time from event to the first matching window frame

Each window contributes its own visible events. A duplicate frame cannot improve the cadence score. Missed positions stay visible in the gap lengths and counts in the JSON. All times below are p95 milliseconds. The earlier run uses the standard guard from the [restart study](../confirmed-input/README.md).

| Appearance and requested rate | SwiftUI | Glassloom | Earlier SwiftUI | Earlier Glassloom |
| --- | ---: | ---: | ---: | ---: |
| Light 60 Hz | 27.011 | 17.770 | 26.724 | 19.100 |
| Light 120 Hz | 19.948 | 18.012 | 20.128 | 28.825 |
| Dark 60 Hz | 26.351 | 18.567 | 27.233 | 18.041 |
| Dark 120 Hz | 20.022 | 30.848 | 19.891 | 33.254 |

**After idle**, each window reported all 36 final positions. SwiftUI settled at 28.584 ms p95 and Glassloom at 20.982 ms. The separate Glassloom Metal presentation clock reported 65.996 ms p95. Twelve final positions needed a second submission and 16 of 32 intermediate positions were absent on that clock. The continuous sweep displayed 1,535 of 1,536 positions in Metal, missing the first light 120 Hz step. All of these counts refer to the new run.

A captured window can include content that a drawable never presented. There is no equivalent drawable clock for the SwiftUI window here. These results cannot establish physical display latency or a performance lead. Repeat on a quiet host with matched presentation measurements, varying order and load.

## Where the time went in Metal

**In all 3,071 displayed sweep positions across both runs, more than half the event-to-presentation time elapsed after GPU completion.** The [probe](../../../../reference/interaction/ButtonReplay.swift) records the encoding hook, command buffer GPU end time and the drawable’s presentation time on a common host clock. Use the earliest positive presentation time per step. Late delivery of a callback cannot inflate this metric. The skipped position has no stage times.

| New sweep | Event to encode | Encode to GPU end | GPU end to presentation | Event to presentation |
| --- | ---: | ---: | ---: | ---: |
| Light 60 Hz | 2.306 | 2.583 | 22.050 | 24.348 |
| Light 120 Hz | 0.629 | 2.347 | 22.108 | 24.346 |
| Dark 60 Hz | 0.743 | 2.402 | 21.712 | 24.333 |
| Dark 120 Hz | 8.314 | 2.461 | 30.074 | 40.492 |

Each column gives an independent p95 in milliseconds. The last column uses the full interval from each event, so adding the other percentiles would give a misleading result. At dark 120 Hz the earlier run also had a long event-to-encode tail (9.358 ms) and a 29.521 ms tail after GPU completion. The earlier light 120 Hz sweep behaved similarly to dark. A theme-specific cause is unproven.

Prioritize a controlled frame pacing experiment. Measure queue depth and display-link phase while keeping the scene and shader fixed. Check both the first update and the last update after idle. Any change must preserve the final position and avoid extra idle submissions. These observations cannot distinguish compositor scheduling from time in a drawable queue.

## Recheck

```sh
study=evidence/interaction/apple-27/button-motion
python3 -m unittest scripts.test_button_motion
python3 scripts/verify-button-presentation.py "$study" --pulses --ordered --check-recorded
python3 scripts/verify-button-motion.py --check-recorded
python3 scripts/verify-button-motion.py "$study/../confirmed-input/pulses" --output "$study/earlier.json" --check-recorded
```

For a fresh capture, build the release probe with `cargo build --locked --release --features presentation-trace --bin glassloom-probe`. Run `scripts/compare-button --isolated --pulses --ordered "${CARGO_TARGET_DIR:-target}/release/glassloom-probe"` on a visible Mac desktop. Pass the new output folder to `python3 scripts/verify-button-motion.py`. Keep the lossless frame atlases, indices and timelines together.
