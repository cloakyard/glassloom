# Desktop gradients

The December 29, 2026 replay passed **288 tile comparisons and 144 update comparisons** for LinearGradient, RadialGradient and AngularGradient. These are decorative sRGB fills. The [SwiftUI reference](../../../reference/interaction/GradientReference.swift) and [Glassloom scene](../../../crates/glassloom/examples/gradients/scene.rs) each place six 160 × 112 pt tiles in a 560 × 360 pt window.

## What changed on screen

- **Linear** uses a horizontal line and an inset diagonal. The horizontal line reverses direction.
- **Radial** uses a 0–76 pt disk and a 20–54 pt ring. Both centers move from the middle to one quarter across and three quarters down.
- **Angular** uses a full turn and a 240° sweep. Both centers move. The full turn rotates by −45°.

The middle color stop moves from 36% to 68% in the shifted state. In the translucent state the original geometry returns and the stops use 20%, 85% and 45% opacity. The last frame restores the original opaque colors. The measured artwork returned to the initial pixels in all 12 desktop configurations. These fills have no independent spring. The replay checks settled changes. Continuous motion and frame delivery remain open.

## Pixel results

The [grader](../../../scripts/check-desktop-gradients.py) converts tagged captures to sRGB and repeats each 1× pixel on the 2× reference grid. It keeps the [existing tile limits](../../../scripts/verify-gradients.py) for mean, p99, peaks and angular outlier count. It also compares the signed RGB change from the initial state to each of the two edits. A change must exceed 10 levels in at least one channel for more than half of each tile, in both renderers. This catches doubled stale frames. The update error limits are 2 channel levels for shifted geometry and 4 for translucent stops.

Each cell gives the largest tile mean absolute error over light and dark appearances on a 0–255 scale. The first number covers opaque fills and the second covers varying opacity. The last column gives errors for signed changes across all six tiles in the same order. [Per-configuration measurements](results.json) include peak differences.

| Target | Linear | Radial | Angular | Change from initial |
| --- | ---: | ---: | ---: | ---: |
| [Mac Metal](../../interaction/gradients/results.json) 2× | 0.922 / 3.258 | 1.369 / 2.108 | 0.799 / 3.300 | 1.183 / 3.435 |
| [Linux X11 and Wayland](../../interaction/gradients/linux/light/results.json) 1× | 1.035 / 3.300 | 1.665 / 2.580 | 1.040 / 3.352 | 1.664 / 3.460 |
| [Linux X11 and Wayland](../../interaction/gradients/linux/dark/results.json) 2× | 0.922 / 3.269 | 1.362 / 2.486 | 0.774 / 3.314 | 1.156 / 3.383 |
| [Windows](../shapes/windows/gradients-light/results.json) 96 DPI | 1.035 / 3.251 | 1.665 / 2.355 | 1.040 / 3.312 | 1.664 / 3.416 |

**Angular seams remain visible at 1×.** Peak channel error reached 221. Up to 105 of 71,680 reference pixels per tile (0.147%) differed by more than 60 levels in a channel, within the existing limit of 0.2%. The new regression check locates each outlier. Up to three per tile fell inside the 2 pt disk around the angular origin. The rest lay within 0.717 pt of the expected seam ray, inside a 1 pt allowance. These location limits describe the recorded scenes. At 2× the largest angular error was 28 levels.

## Input, focus and accessibility

The [Rust renderer](../../../crates/glassloom/src/gradient.rs) paints a canvas. The [example](../../../crates/glassloom/examples/gradients.rs) owns the input. The grader checks the render path for added hit boxes, focus handles, actions and event handlers. All 36 external accessibility observations kept focus on the window and exposed no interactive gradient children.

- **Mac.** The [SwiftUI](../../interaction/gradients/light/swiftui/conditions.json) and [GPUI](../../interaction/gradients/light/gpui/conditions.json) windows ran on macOS 27.2.1 (26B131), active at 2× with standard contrast, transparency and motion. Both used scripted state changes. The [macOS 27.3.1 (26C91) release build replay](../../performance/gradient-raster/README.md) matched all 16 archived normalized images across the two apps and two appearances. The separate [SwiftUI AX](../shapes/mac/gradients-swiftui.json) and [GPUI AX](../shapes/mac/gradients-gpui.json) clients observed initial light windows without sending keys. Only window chrome exposed buttons.
- **Linux.** The [original software Vulkan captures](../../interaction/gradients/linux/) record llvmpipe and scale but omit the OS build. [Debian 13 ARM64](../shapes/linux/light/x11-1/gradients/tree.json) repeated the first two states in eight configurations with identical pixels. Tab left every initial frame unchanged. C advanced the board. All 24 AT-SPI snapshots showed an active focused frame without child actions.
- **Windows.** [Windows Server 2022 build 20348](../shapes/windows/environment.json) repeated all eight [original images](../../interaction/gradients/windows/) pixel for pixel. The [light](../shapes/windows/gradients-light/observations.json) and [dark](../shapes/windows/gradients-dark/observations.json) runs added a Tab step before the C key sequence. Tab preserved the initial pixels and all ten UI Automation queries showed an enabled, focused window without child controls.

This scope covers the artwork before glass composition. Other interpolation spaces, repeated stops against SwiftUI, reversed radii, animated transforms, multiple turns, high contrast, reduced settings, inactive windows, direct pointer and touch routing, screen reader speech and physical presentation timing remain unverified. Linux and Windows results come from archived runs. The latest Rust optimization has a [separate pixel equivalence test on Mac](../../performance/gradient-raster/README.md).

## Repeat

With NumPy and Pillow installed, run the following from the repository root.

```sh
python3 scripts/check-desktop-gradients.py
python3 -m unittest discover -s scripts -p 'test*gradients.py'
```

Use `--json` to print the measurements. On a 2× Mac, run `scripts/compare-gradients` and pass its output directory to `python3 scripts/check-desktop-gradients.py --compare-mac DIRECTORY`. That additional check compares each new image to the corresponding archive after profile conversion. The [canvas replay instructions](../shapes/README.md#repeat) cover external accessibility clients and Linux capture.
