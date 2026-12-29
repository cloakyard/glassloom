# Paths, canvas symbols and inherited corners on macOS

[112 mounted states](results.json) · [Light](light/states.json) · [Dark](dark/states.json) · [SwiftUI hits](swiftui/input.json) · [CPU hit timings](../../../performance/path-hits/README.md)

We compared the public [paths example](../../../../crates/glassloom/examples/paths.rs) with [SwiftUI Canvas](../../../../reference/interaction/CanvasReference.swift) and [Path](../../../../reference/interaction/PathReference.swift) on December 29, 2026. The host was an Apple M2 Max running [macOS 27.3.1 and Xcode 27.3](host.txt). Both scenes used 560 × 360 pt at 2× in light and dark. Increase Contrast, Reduce Motion and Reduce Transparency were off. SwiftUI used ImageRenderer. The [Metal replay](../../../../reference/interaction/CanvasReplay.rs) used a hidden window with in-process GPUI mouse and key events and AppKit accessibility actions. These runs did not take foreground focus.

## What changed

A developer can [transform and dash a path](../../../../docs/integration.md#draw-a-path-in-a-canvas) once and reuse it across redraws. The [stamps scene](../../../../crates/glassloom/examples/paths/stamps.rs) draws five copies of a two-path symbol and shares their transformed paths between painting and hit testing. SwiftUI resolves the same symbol in its canvas. Compare the [selected tilted mark](light/sheared.png) with [SwiftUI](swiftui/light-marks-0-4.png) and the [mirrored scene](dark/mirrored.png) with [SwiftUI](swiftui/dark-marks-2-0.png).

| Lowest mask overlap with SwiftUI | Light | Dark |
| --- | ---: | ---: |
| Outer, relative, concentric and nested corners | 0.9977 | 0.9977 |
| Cubic and quadratic filled contours | 0.9976 | 0.9959 |
| Translated and clipped overlapping layers | 0.9968 | 0.9968 |
| Repeated symbols, including selected marks | 0.9919 | 0.9900 |
| Solid stroke | 0.9717 | 0.9702 |
| Dashed stroke | 0.9476 | 0.9381 |

The [verifier](../../../../scripts/verify-desktop-canvas.py) computes intersection over union of masks classified by the closest scene color. The dash pattern is 15, 7, 4 pt with phases of 0, 9 and −6 pt. Narrow dashes show the largest difference at antialiased edges. These mask scores do not measure color accuracy or animation latency.

## Inputs and redraws

- Each appearance includes [36 contour states](light/contours/states.json). All 32 probes per appearance matched SwiftUI Path.contains under nonzero and even-odd winding, including the reversed hole. The [offset layers](dark/contours/offset.png) preserve their clip while the stroke crosses it. The corner checks cover 8, 18 and 24 pt insets, a nested parent and the case where padding consumes the corner radius. Restored pixels match the initial frame.
- Each appearance adds 20 stamp states. Pointer checks cover all five marks, selecting the front mark during overlap, misses and a point inside the original shape but outside its clip. The accessible Next button cycles layouts. AppKit accessibility focus produces a [visible ring](light/focus.png). Space and an accessibility press both advance. Holding [depresses the button](light/held.png). Releasing outside restores its focused appearance without advancing. Releasing inside advances once. C cycles the layouts by keyboard.
- The [hit optimization](../../../performance/path-hits/README.md) skips curve branches outside the horizontal ray. Two separate Mac runs produced identical Metal images, hit logs and reports before and after that change. Repeated images are stored once per scene and appearance.

The SwiftUI input reference evaluates geometry directly. The Next button belongs to the replay host and is outside the native image comparison. AppKit checks cover the focus and press behavior of that button. Individual decorative marks have no accessible actions. Physical pen and touch, spoken announcements, live frame pacing, arbitrary blend modes, asymmetric padding and additional scales remain unverified here.

## Reproduce

From the repository root, check the archive with Python 3, NumPy and Pillow.

```sh
python3 scripts/verify-desktop-canvas.py | diff -u evidence/verification/canvas/mac/results.json -
python3 -m unittest scripts.test_desktop_canvas
```

For new captures use a prepared macOS Rust workspace, Xcode and a 2× display. Choose an unused directory.

```sh
python3 scripts/verify-desktop-canvas.py --capture target/canvas-comparison
python3 scripts/verify-desktop-canvas.py --captures target/canvas-comparison
```
