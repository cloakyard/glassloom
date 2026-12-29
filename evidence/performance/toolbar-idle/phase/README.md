# Sampling toolbar lift and tint together

The [toolbar controller](../../../../crates/glassloom/src/toolbar_highlight.rs) now computes the fade weight at the same instant as the lift of the shared lens. Paint resolves the destination tint from the current hit test. A new press during release still samples the original transition at the input timestamp. Enabling Reduce Motion stops the lift and applies the requested tint immediately.

## Timing agreement

The [first optimization](../README.md) left each active member reading the clock again in paint. With a simulated delay of 16.667 ms between layout and paint, **461 of 2,674 samples** had a different signed opacity from the same controller with zero delay. The revised controller matched all 2,674 at that offset and all 16,044 across the six offsets. The lift and request for another frame matched throughout.

| Simulated paint delay (ms) | Peak absolute opacity difference before | After |
| ---: | ---: | ---: |
| 0 | 0 | 0 |
| 1 | 0.02136 | 0 |
| 4 | 0.08251 | 0 |
| 8.333 | 0.16331 | 0 |
| 16.667 | 0.29532 | 0 |
| 33.333 | 0.47868 | 0 |

The [delay replay](delay.rs) uses 54 mouse commands and 2,674 frame times from six light and dark [SwiftUI toolbar recordings](../../../interaction/library-toolbar-motion/) on macOS 27.2.1 (26B131), with standard motion. Both versions receive identical input. A second clock read within a frame returns the layout time plus the chosen offset. The reference is the original controller at the original layout time. The [results](replay.delays.csv) measure sensitivity to delay. The offsets are synthetic and the opacity difference is a model value, independent of background pixels.

## Controller cost

Clock reads during layout and paint fell from **2,972 to 1,489** (49.9%). Event timestamps and initialization are excluded. Median nanoseconds per sample on Apple M2 Max, macOS 27.3.1 (26C91), Rust 1.101.0 with optimization, December 29, 2026 follow.

| State | [First run](replay.csv) before → after | [Repeat under simulator load](repeat.csv) before → after |
| --- | ---: | ---: |
| Rest | 3.96 → 2.10 | 7.16 → 2.12 |
| Hover | 4.03 → 2.09 | 3.95 → 2.08 |
| Settled after release | 3.98 → 2.10 | 3.94 → 2.10 |
| Press in motion | 83.41 → 44.86 | 92.68 → 47.07 |
| Settled hold | 75.33 → 43.91 | 116.64 → 62.28 |
| Moving outside while held | 75.49 → 44.18 | 105.41 → 71.90 |
| Release in motion | 82.64 → 44.39 | 120.82 → 63.76 |

The [driver](measure.py) reuses the original timing loop, alternating order for two warmup and twelve recorded pairs of 65,536 samples each. The CSVs store total nanoseconds per batch. These timed runs use the real clock without injected delays. Both checkouts are local development revisions, `cd3e74fb3` and `daa0cc38e`. One additional attempt between the two runs stopped when motion finished during a batch. The driver rejects such a batch so a settled control cannot count as an active press. Background work was uncontrolled. Press, outside and release improved in every recorded pair.

## Reproduce

Run from a checkout containing the benchmark revisions and the archived toolbar recordings. The driver runs seven extracted tests with a drop callback standing in for a subscription. The Cargo suite also covers paired geometry in a prepared checkout.

```sh
python3 evidence/performance/toolbar-idle/phase/measure.py /tmp/glassloom-phase.csv
cargo test --locked -p glassloom --lib toolbar_highlight
```

The replay excludes GPUI state access, drawing and display presentation. Hardware touch, rendered brightness and end-to-end frame cost remain unverified by this comparison.
