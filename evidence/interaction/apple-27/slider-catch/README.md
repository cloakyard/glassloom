# Catching a returning slider thumb

A press during release should arrest the fall and lift the glass again. In the [previous recordings](../slider-recoil/README.md), the GPUI thumb often stayed too narrow for the first 40–60 ms after the new press. [The shared thumb](../../../../crates/glassloom/src/slider.rs) now starts with the incoming velocity and returns to the ordinary press curve within the same 40 ms used to brake stretch.

The new press uses the usual 125 ms lift. The launch rate is capped at three times the remaining distance divided by that duration, keeping the cubic monotone. The correction for incoming velocity falls to zero with zero slope. Near rest the correction ends even sooner to keep lift positive. The same motion applies to a mouse press and a direct touch preview. The host value, rail, hit area, tracking, uninterrupted releases and Reduce Motion behavior are unchanged.

## Matched comparison

On macOS 27.3.1 (26C91) the [fixture](../../../../reference/interaction/SliderReplay.swift) sent scripted mouse commands to 24 key windows at 2× with standard motion, contrast and transparency. Each group shared one SwiftUI reference between two smooth GPUI builds. Launch order alternated. Both Metal schedules ran in light and dark appearances twice. Each window repeated six alternating 58 pt drags, then released, pressed again at the endpoint and released after a hold.

In all eight matched groups the revised build had lower mean absolute width error during the 220 ms following the new press. The [results](regrip/results.json) retain each leg, including the ones that got worse. Each leg compares the last visible frame on each command clock, weighted by how long it stayed visible. The p95 is across the 24 per-leg errors per schedule.

| Width error, pt | Three drawables, prior → revised | Two drawables, prior → revised |
| --- | ---: | ---: |
| Release to next press, shorter actual gap | 0.473 → 0.519 | 0.457 → 0.457 |
| First 220 ms after pressing again | 0.614 → 0.496 | 0.749 → 0.579 |
| p95 after pressing again | 1.002 → 0.862 | 1.119 → 0.908 |
| Minimum width during the interruption | 1.000 → 1.000 | 1.229 → 1.146 |
| First 220 ms after final stationary release | 0.421 → 0.393 | 0.352 → 0.339 |

### When the new press helps

The table uses requested timings. The release gap is the time from mouse up to the next mouse down. The largest actual difference between corresponding gaps was 13.5 ms. Each cell averages four windows.

| Pause after drag, ms | Release gap, ms | Three drawables, prior → revised, pt | Two drawables, prior → revised, pt |
| ---: | ---: | ---: | ---: |
| 18 | 44 | 0.330 → 0.586 | 0.369 → 0.463 |
| 50 | 80 | 0.352 → 0.404 | 0.422 → 0.491 |
| 105 | 110 | 0.656 → 0.433 | 0.942 → 0.665 |
| 160 | 80 | 0.658 → 0.414 | 0.803 → 0.425 |
| 230 | 44 | 0.584 → 0.411 | 0.840 → 0.500 |
| 420 | 110 | 1.104 → 0.728 | 1.119 → 0.931 |

**The two shortest pauses got worse.** Before the new press could act, the revised thumb was already wider than SwiftUI at mouse up by 0.81 and 0.69 pt on average for those two settings. At the shortest pause, the revised minimum width was 26.00 pt compared with 25.38 pt in SwiftUI and 25.00 pt previously. At the 50 ms pause, both GPUI builds still narrowed to 22.00 pt compared with SwiftUI’s 22.75 pt. A single timing correction to the minimum would push those cases in opposite directions.

A useful follow-up would vary stroke speed while keeping the distance and release gap fixed, then compare the extra width at mouse up with the width at the next contact. That would help distinguish residual stretch from the timing of the new lift. The present study pairs each pause with one requested gap. It cannot establish effects on other input hardware, displays or renderers. Touch preview was tested in Rust only.

## Reproduce

The [probe hashes](regrip/builds.json) identify builds from `d1e8d3fe` and the runtime in `b9977f2f`. Use the same Cargo profile in both checkouts. For a fresh study, run `scripts/compare-slider-pacing --regrip --probes PRIOR REVISED --pack OUTPUT`.

From the repository root, regrade the preserved pixel rows using Python with NumPy and Pillow.

```sh
scripts/compare-slider-pacing --regrip --check-recorded evidence/interaction/apple-27/slider-catch/regrip
python3 - <<'PY'
import json
from pathlib import Path
import numpy as np

runs = json.loads(Path('evidence/interaction/apple-27/slider-catch/regrip/results.json').read_text())['runs']
for mode in ('regrip', 'regrip-double'):
    for build in ('before', 'after'):
        errors = np.array([[leg['catch_pt'] for leg in group[build]['leg_errors']]
                           for key, group in runs.items() if key.startswith(mode + '/')])
        print(mode, build, errors.mean(axis=0).round(3), 'p95', round(np.percentile(errors, 95), 3))
PY
```
