# Slider stretch and recoil

The largest width errors came **after the pointer stopped, while the mouse stayed down**. On a 60 pt stroke at about 428 pt/s, the GPUI thumb peaked 0.5 pt narrower than SwiftUI. At about 689 pt/s it peaked 0.5 pt wider. Reducing stretch everywhere would worsen the first case.

## Speed and distance

The [fixture](../../../../reference/interaction/SliderReplay.swift) sent scripted mouse commands to six windows on macOS 27.3.1 (26C91) at 2× with standard motion, contrast and transparency. Each window ran seven outward and return pairs, holding for 420 ms after every stroke. SwiftUI ran between GPUI’s two smooth Metal schedules. Their launch order reversed in dark appearance.

Each row averages both directions and appearances. Speed uses SwiftUI’s actual command intervals. The peak includes the first 120 ms after the last command. The [results](results.json) include both GPUI speeds and the minimum width during 120–360 ms of recoil.

| Travel | Command spacing | Speed | SwiftUI peak | GPUI peak, 3 drawables | GPUI peak, 2 drawables |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 60 pt | 5 pt every 40 ms | 119 pt/s | 27.125 pt | 27 pt | 27 pt |
| 60 pt | 5 pt every 20 ms | 230 pt/s | 28 pt | 27.5 pt | 27.5 pt |
| 60 pt | 5 pt every 10 ms | 428 pt/s | 28.5 pt | 28 pt | 28 pt |
| 60 pt | 15 pt every 20 ms | 689 pt/s | 28 pt | 28.5 pt | 28.5 pt |
| 30 pt | 10 pt every 20 ms | 460 pt/s | 27.125 pt | 27.5 pt | 27.5 pt |
| 60 pt | 10 pt every 20 ms | 460 pt/s | 28.125 pt | 28.25 pt | 28.375 pt |
| 80 pt | 10 pt every 20 ms | 463 pt/s | 28.5 pt | 28.5 pt | 28.5 pt |

At the same requested speed in the final three rows, SwiftUI narrowed to 25, 24 and 23.75 pt. Both GPUI schedules reached 25 pt on the first two and about 24.5 pt on the longest stroke.

## Visible error

| Mean absolute width error | Moving | 0–120 ms after last command | 120–360 ms |
| --- | ---: | ---: | ---: |
| Three drawables | 0.268 pt | 0.475 pt | 0.587 pt |
| Two drawables | 0.256 pt | 0.493 pt | 0.578 pt |

The [grader](../../../../scripts/compare-slider-strokes) measures a ScreenCaptureKit row 4 pt above the track. It weights each visible frame by time, comparing the shorter shared drag interval and then aligning on each last command. All 28 strokes per mode have equal weight. All four GPUI recordings delivered 114 edits each. All six windows matched 17 host readings and returned to center in both the stream and a separate still.

Rim shading and half-point pixel increments affect width. One recording per mode and appearance cannot isolate input speed from display timing. This study leaves physical touch, reduced motion and other refresh rates open. See the [separate release and re-grip study](../slider-return/README.md).

## Reproduce

From the repository root with NumPy and Pillow, regrade the archived pixel rows and clocks.

```sh
scripts/compare-slider-strokes --check-recorded evidence/interaction/apple-27/slider-strokes
```

For a fresh foreground run on a prepared Mac, use a probe built with the stroke fixture in `b952a3f7` or later.

```sh
cargo build --locked -p glassloom-probe
scripts/compare-slider-strokes --probe target/debug/glassloom-probe --pack target/stroke-review
```
