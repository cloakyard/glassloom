# Moving default glass at fractional positions

A 1 pt step hid a difference in the dark gray lens. On Windows, all 48 one-point changes were closer to the SwiftUI change than to zero. At half a point, 80 of 96 passed that comparison. All 16 misses involved gray moving horizontally in dark appearance. At a quarter point SwiftUI held still on alternate commands. Both Glassloom renderers continued moving. Snapping every Glassloom control to match this one settled reference could introduce visible steps in a drag.

## Results

The [grader](../../../../scripts/verify-default-fractional.py) subtracts consecutive RGB frames on the same 2× grid, including the rim and shadow. It compares the signed change to SwiftUI at identical requested positions, taking every first, second or fourth sample. Each path starts at zero, moves to +2 pt, reverses to −2 pt and returns to zero. Each crop spans 120 × 104 pt around a 76 × 72 pt lens.

Each cell gives the root mean square error relative to a frozen lens for **¼, ½ and 1 pt steps**, in that order. Zero means an exact match. Above one, even a stationary lens has less error over that path. The [data](results.json) also record the gain along the SwiftUI change. Gain above 0.5 means the measured change is closer to SwiftUI than to zero. These two comparisons answer different questions.

| Appearance and direction | Metal 2× | Windows 1× |
| --- | --- | --- |
| Light · gray horizontal | 0.891 / 0.385 / 0.315 | 0.922 / 0.772 / 0.641 |
| Light · plum and amber vertical | 0.887 / 0.488 / 0.407 | 0.940 / 0.796 / 0.645 |
| Light · teal and cream diagonal | 0.999 / 0.482 / 0.409 | 0.966 / 0.786 / 0.601 |
| Dark · gray horizontal | 0.927 / 0.459 / 0.441 | 0.982 / 0.887 / 0.793 |
| Dark · plum and amber vertical | 0.959 / 0.629 / 0.568 | 1.033 / 0.918 / 0.775 |
| Dark · teal and cream diagonal | 1.020 / 0.589 / 0.541 | 1.022 / 0.882 / 0.731 |

Each appearance and axis produced 17 distinct Glassloom poses and nine SwiftUI poses. SwiftUI rounded half-pixel ties toward positive coordinates in this fixture. Every return to a pose was byte-identical. Across each platform's 96 quarter-point intervals where SwiftUI moved, all 96 improved on the frozen baseline. The pooled score above includes the other 96 intervals where SwiftUI held still. Those holds explain why some pooled scores exceed one. The chart pairs each color with one axis, so it cannot isolate the effect of color from the effect of direction.

## First visible Windows read

On December 30, 2026 the Windows 11 ARM64 guest ran in UTM at 96 DPI on the Red Hat VirtIO GPU with Neptune. The [driver](../../../../ports/windows/shape_fractional.py) sent C to a foreground shapes window. Each pose has an independent marker outside the measurement area. The driver polled the composited client with BitBlt until the requested marker arrived, then compared the full frame with an independent read after at least 80 ms and a compositor flush. All 128 commanded changes matched their settled reads. Both passes matched each other inside the measured tiles. Both starting poses matched the corresponding [previous Windows capture](../windows-arm/README.md) outside the marker and bottom eight rows.

| Before polling | Appearance | Previous pose on first read | Median to first matching read | p95 |
| --- | --- | ---: | ---: | ---: |
| DwmFlush | Light | 0/32 | 20.84 ms | 22.93 ms |
| DwmFlush | Dark | 0/32 | 20.73 ms | 23.33 ms |
| No wait | Dark | 18/32 | 14.96 ms | 29.27 ms |
| No wait | Light | 14/32 | 15.02 ms | 30.77 ms |

These measurements include key delivery, any requested wait, polling and bitmap copies. They cannot establish physical presentation time, frame pacing or touch latency. A previous pose on the first immediate poll does not prove a dropped frame.

## Reproduce

The [SwiftUI reference](../../../../reference/interaction/ShapeReference.swift) and [Metal probe](../../../../reference/interaction/ShapeMotion.swift) used macOS 27.3.1 (26C91), Apple M2 Max, 2×, active key windows, standard contrast, motion and transparency. The scripted reference warmed up by moving out and back before recording. An idle warmup left changes of up to two RGB levels on fixed rows. Metal received right-arrow events and used three drawables. A second run of the combined Mac capture command reproduced all 132 SwiftUI and Metal crops byte for byte. Both Mac captures settled for 400 ms per pose. The shared [scene](../../../../crates/glassloom/examples/shapes/scene.rs) passes fractional bounds directly to the control's painter to avoid layout snapping. This tests the material independently of a gesture recognizer.

Run these commands from the repository root with NumPy and Pillow. The [capture manifest](capture.json) maps every observation to a lossless PNG row by its sRGB digest. The archive retains just the three lens crops. Windows full-client hashes were checked during packing. The original desktop pixels outside the client corners are excluded. The grader checks the endpoints against eight possible directions plus rest, excluding the fixed background seam. It expands Windows pixels to 2× by nearest neighbor.

```sh
python3 scripts/test_default_fractional.py
python3 scripts/verify-default-fractional.py
```

For fresh captures run `scripts/compare-shapes --fractional` on a 2× Mac and note its output directory. Cross-build with `scripts/build-windows-arm64 -o target/shapes.zip shapes`. In the Windows desktop session with the executable extracted, run both commands from the checkout with Pillow installed. The driver temporarily switches app appearance and restores it afterwards.

```powershell
python ports/windows/shape_fractional.py .\shapes.exe first\sweep
python ports/windows/shape_fractional.py .\shapes.exe second\sweep --ungated
```

Copy both directories into the Mac capture directory under `windows/`. Use a fresh output directory to keep the original report for comparison.

```sh
python3 scripts/verify-default-fractional.py --pack "$capture" --folder "$capture/graded"
```
