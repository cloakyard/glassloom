# Drawing and hit testing on Windows and Ubuntu

[Windows results](windows/results.json) · [Ubuntu results](ubuntu/results.json) · [Mac and SwiftUI references](../mac/README.md) · [Hit test timings](../../../performance/path-hits/README.md)

Each ARM64 guest ran the [public paths example](../../../../crates/glassloom/examples/paths.rs) in light mode at 560 × 360 px and 1× on December 29, 2026. We ran the two UTM guests separately. Windows 11 build 26300.10251 used Direct3D 11 at 96 dpi, pointer input, SendKeys and UI Automation. Ubuntu 26.10 ran on X11 in Xvfb with Mesa software Vulkan, xdotool and AT-SPI.

## What the comparison checks

Each guest recorded 52 states. We used 36 for the [contours](windows/contours/states.json) and 16 for the [transformed symbols](ubuntu/paths/states.json). All 32 contour presses per guest agreed with [SwiftUI hit tests](../mac/swiftui/input.json), including reversed winding and an even-odd hole. The image stayed unchanged during the probes and returned to its original pixels after the layout cycle.

The second scene draws five copies of a symbol. The replay selects the front mark at an overlap, hits [sheared](windows/paths/sheared.png) and [mirrored](ubuntu/paths/mirrored.png) marks, and checks that a clipped point misses. Tab moves focus to Next and paints a visible ring. Space, an accessibility action and the C key each change layouts. The verifier checks the selected symbol and layout after every input and compares the painted scene with SwiftUI. The Next button belongs to the example and is checked separately.

| Lowest mask overlap with SwiftUI | Windows | Ubuntu |
| --- | ---: | ---: |
| Inherited corners | 0.9942 | 0.9951 |
| Filled paths | 0.9901 | 0.9910 |
| Translated and clipped layers | 0.9903 | 0.9904 |
| Transformed symbols | 0.9765 | 0.9763 |
| Solid stroke | 0.9228 | 0.9232 |
| Dashed stroke | 0.8721 | 0.8829 |

The [verifier](../../../../scripts/verify-canvas-guests.py) expands each 1× pixel to a 2 × 2 block for comparison with the native 2× mask. The score is the intersection divided by the union. Fine antialiased strokes lose coverage on a coarse grid. For this solid curve the best 1× mask can reach 0.9257. For dashes the limit varies by phase.

## Windows curve coverage

The Windows guest's VirtIO adapter supported four samples per pixel for BGRA8. Eight samples were unavailable. The [original 6 pt stroke](before/windows.png) scored 0.9082, missing the existing tolerance of 0.006 below the grid limit. The [updated stroke](windows/contours/standard.png) reached 0.9228, within 0.003 of that limit. The original frame remains a failing fixture in the [regression tests](../../../../scripts/test_canvas_guests.py).

The [Windows path patch](../../../../patches/gpui-0.2.2-windows-path-tiles.patch) renders an isolated solid path at twice the width and height in the existing four-sample target. The copy uses the linear sampler to average each group of four pixels. This requires at least 48 vertices, at most 65,536 output pixels and room in the target. Gradients, patterns, batches of paths and other sample counts keep the existing mapping. It adds raster work without a new texture or pass. We have no GPU frame-time measurement for this change.

These captures cover the light 1× configuration. Dark guest rendering, fractional scaling, Wayland, physical pen input, speech, blend modes beyond the example and sustained frame pacing need separate checks.

## Reproduce

Build the paths example for the [selected platform](../../../../docs/integration.md). Generate the shared plan from the repository root.

```sh
python3 scripts/verify-canvas-guests.py --plan paths.json
```

On Linux run the following command with an unused output directory.

```sh
scripts/capture-search-linux --paths paths.json ink ./paths
```

On a disposable Windows desktop at 100% scaling use PowerShell. This drives the foreground window.

```powershell
.\ports\windows\search-panel.ps1 -Executable .\paths.exe -Plan .\paths.json -OutputDirectory .\ink
```

Bring the capture folder back to the checkout with the reference images. Use Python with NumPy and Pillow.

```sh
python3 scripts/verify-canvas-guests.py --captures ink
python3 -m unittest scripts.test_canvas_guests
```
