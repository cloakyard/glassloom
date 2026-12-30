# Scrolling under three default glass shapes on Windows

On December 30, 2026, Windows 11 ARM64 build 10.0.26300 in UTM received injected [Windows touch contacts](../../../../../ports/windows/touch_input.py) at 96 DPI. The [scroll_glass example](../../../../../crates/glassloom/examples/scroll_glass/scene.rs) places Clear, Regular and Frosted default shapes above a single vertical scroll view. Each drag began at a shape’s center. The [replay](../../../../../ports/windows/shape_scroll.py) made six moves about 30 ms apart, then sampled the 520 × 352 client area after release. These measurements describe host scrolling. The shapes have no independent action.

## What happened after release

The [paired run](results.json) recorded 533 reads and 239 distinct RGB frames with no rejected reads. Every offset below comes from the exposed background. Larger values mean the content moved upward.

| Gesture | Light, px | Dark, px |
| --- | ---: | ---: |
| Regular, 72 px upward drag, first read → rest | 72 → 260 | 75 → 260 |
| Clear, 60 px downward drag, first read → rest | 199 → 42 | 199 → 42 |
| Frosted, 78 px upward drag, first read → last before recontact | 122 → 175 | 121 → 175 |
| First held read → steady held position | 183 → 190 | 183 → 185 |
| Regular, 60 px upward drag with cancellation | 250 throughout | 245 throughout |

Both uninterrupted releases coasted without a sampled reversal. The first reads of the final offsets completed 1.76–1.77 seconds after lift. The catch applied a new stationary contact about 160 ms into the third coast, requesting renewals every 16 ms. **The first read during the hold still showed motion.** The next read, completed 39.84 ms after recontact in Light and 39.41 ms in Dark, began a sequence of 11 identical held reads in each appearance. Lifting again left the position unchanged for the entire observation. Cancellation retained the distance already dragged without further movement in 22 Light and 24 Dark reads.

## How the verifier checks motion

The first band color and its remaining height at x = 8 determine the scroll offset. Every row at x = 8 and x = 511 must then agree exactly with the ten known 96 px bands. The verifier uses the recorded sequence of reads, including visits to previously seen frames. Each archived RGB frame must match the digest taken in the VM. Each of the three lens interiors must differ from the bare bands by more than one code per channel on average.

Within a single coast, the verifier compares consecutive reads when the step is 2–13 px and a band edge ends less than 20 px from the lens centerline. All three 28 × 52 interior patches changed in each of 30 Light and 31 Dark pairs. The smallest mean absolute channel changes across both appearances were 2.756 for Clear, 2.204 for Regular and 0.909 for Frosted on a 0–255 scale.

The timestamps bound CPU readback. They do not measure display cadence, touch latency or the precise moment a coast stopped. This run excludes physical fingers, other scale factors and reduced motion. The [SwiftUI geometry reference](../Masks.swift) supplies no inertial timing target. Matching the dark 1× rim remains a separate optical check.

## Recheck

From the repository root with Python, Pillow and NumPy, run the [verifier](verify.py) and [counterexamples](test_replay.py).

```sh
d=evidence/verification/shapes/scroll/windows
python3 "$d/verify.py"
python3 "$d/test_replay.py"
```

For a fresh capture use a free, unlocked 96 DPI Windows test desktop with default motion. The script changes the app appearance temporarily and restores it after each pass. Build the Windows example with the glass renderer and supply the resulting executable. Use fresh folders.

```powershell
cargo build --locked -p glassloom --features windows-glass --example scroll_glass
python ports/windows/shape_scroll.py target/debug/examples/scroll_glass.exe target/shape-scroll
python evidence/verification/shapes/scroll/windows/verify.py --pack target/shape-scroll --folder target/shape-samples
python evidence/verification/shapes/scroll/windows/verify.py --folder target/shape-samples
```
