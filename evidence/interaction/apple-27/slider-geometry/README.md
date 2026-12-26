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
