# Mac slider geometry

On macOS 27.3.1 (26C91), SwiftUI drew its track across the entire control. The center of the resting 20 pt thumb stopped 10 pt inside each end. A stepped control placed its dots on the same path. The Metal implementation uses that geometry for painting, smooth tracking, pointer mapping and the probe's target coordinates. The 26.x layout and the Windows and Linux layouts retain their previous spacing.

The fixture sets five values from 0% to 100% in continuous and stepped controls. Three columns are 140, 280 and 408 pt wide. The public GPUI control and SwiftUI are in separate windows at 2× with standard contrast. This measures the horizontal geometry of settled controls without input. The [Settings replay](../settings/README.md) covers a live drag.

| Measurement | Samples | Earlier mean / max error | Revised mean / max error |
| --- | ---: | ---: | ---: |
| Thumb center | 60 | 3 / 5 pt | 0 / 0 pt |
| Rail endpoint | 24 | 15 / 15 pt | 0 / 0 pt |
| Tick center | 126 | 2.10 / 4 pt | 0 / 0 pt |

The [baseline](before.json) explicitly enabled the dots. The [revised capture](geometry.json) uses the Mac default. The reader locates the white cap, compares the rail against the backdrop on three interior rows and takes the median across five rows to reveal obscured dots. Zero means agreement at the sampled pixel resolution. The test allows up to 0.5 pt difference. It does not grade shadows, color, refraction, vertical spacing or response time.

| Appearance | SwiftUI | GPUI |
| --- | --- | --- |
| Light | [Reference](light/swiftui/rails.png) | [Metal](light/gpui/rails.png) |
| Dark | [Reference](dark/swiftui/rails.png) | [Metal](dark/gpui/rails.png) |

Check the saved pixels from the repository root or run the live comparison on a 2× Mac.

```sh
python3 scripts/verify-slider-geometry.py evidence/interaction/apple-27/slider-geometry --check-recorded
scripts/compare-slider-motion --geometry
```

## Tracking a moving thumb

The following results precede the [display-link comparison](../slider-pacing/README.md), which also archives the earlier continuous measurement rows.

The pointer replay used AppKit events in light and dark mode at 2×, first in one launch order and then the reverse. The [stepped controls](../slider-stepped/results.json) used a 272 pt width and 252 pt of travel, with 20 intervals. All four modes published 256 changes across 32 drags each. SwiftUI can also repeat the initial value on press. The [continuous replay](continuous.json) used a 252 pt control and measured the fast strokes and reversals. Each mode had 104 timing observations. The reported errors compare rendered centers, in points, against SwiftUI at corresponding times.

| Mode | Stepped mean error | Continuous mean error | Stepped frames between stops |
| --- | ---: | ---: | ---: |
| SwiftUI | Reference | Reference | 411 / 546 |
| Direct with early redraw | 4.494 | 4.117 | 0 / 510 |
| Smooth | 2.878 | 3.097 | 329 / 508 |
| Smooth with two Metal buffers | 6.110 | 7.238 | 379 / 546 |

The smooth mode with two buffers interpolated yet trailed the other smooth mode. On the continuous trial, median response was 27.57 ms and 13.43 ms respectively. Interpolation alone does not establish low latency. With Reduce Motion supplied to the control, all 16 additional stepped drags stayed on the grid and kept the held width. System motion settings were unchanged.

One preliminary run had a 64.15 ms input gap, over the 60 ms limit. The table uses a full repeat. The previous verifier assumed that a declined early redraw also disabled interpolation. Since [the tracking change](../../../../crates/glassloom/src/slider_control.rs), a normal frame callback also drives smoothing. The verifier now requires at least two intermediate positions on each smooth leg in either buffer configuration. It still requires zero on the direct and reduced legs. Historical archives without the tracking mode field retain their original expectations.

The stepped archive includes measured rows, event clocks and independently captured final stills. The continuous archive contains the report only. Use the following commands to grade the saved stepped pixels and repeat the live runs.

```sh
python3 scripts/verify-stepped-swiftui.py evidence/interaction/apple-27/slider-stepped --check-recorded
scripts/compare-slider-motion --stepped
scripts/compare-slider-motion --travel
```
