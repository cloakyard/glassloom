# Shapes, adaptive color and decorative images

On December 28, 2026, we compared **Rectangle, RoundedRectangle, Circle, Capsule, Color and Image**. The [grader](../../../scripts/verify-shape-parity.py) reuses the original SwiftUI thresholds on the source pixels. The six representative cases cover circular corners, adaptive sRGB, and decorative RGBA images. They exclude arbitrary vector paths, wide gamut, named assets and symbols.

## Appearance and input

The SwiftUI [shape](../../../reference/interaction/ShapeReference.swift), [color](../../../reference/interaction/GradientReference.swift) and [bitmap](../../../reference/interaction/BitmapReference.swift) recordings used active windows on macOS 27.2.1 (26B131), 2×, standard contrast, transparency and motion. The [desktop comparison](../../../docs/research.md#shape-outlines-and-glass) includes 336 archived Glassloom states across 12 light and dark configurations. The Web replay adds 108 new captures.

| Renderer | Lowest fill overlap | Lowest inside stroke overlap | Lowest glass circle or circular capsule overlap | Largest bitmap edge offset | Largest bitmap tile mean error | Largest swatch mean error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Mac Metal](../../interaction/shapes/results.json), 2× | 99.71% | 97.28% | 99.67% | 0.5 pt | 1.497 | 7.333 |
| [Linux X11 and Wayland](../../interaction/shapes/linux/), 1× and 2×, llvmpipe | 98.74% | 90.78% | 98.55% | 0.5 pt | 2.928 | 6.667 |
| [Windows Server 2022](../../interaction/shapes/windows/environment.json), build 20348, 96 DPI | 98.74% | 90.15% | 98.41% | 0.5 pt | 2.658 | 6.667 |
| [Web](web/), three engines at 2× | 99.71% | 97.87% | 99.31% | 0.5 CSS px | 0.903 | 6.667 |

- **Shapes.** The four silhouettes changed from 128 × 64 pt to 64 × 88 pt in right-to-left layout. The circle stayed centered at 64 pt. The third frame used a 4 pt inside stroke at the initial size. All four returned to their original pixels. All 378 scripted mouse probes agreed with the [SwiftUI hit sequence](../../interaction/shapes/light/swiftui/hits.txt), including misses and two additional control shapes. SwiftUI logs completed taps and GPUI logs mouse down. Compare target ownership only.
- **Color.** Three [sRGB swatches](../../interaction/gradients/results.json) and six companion gradients changed direction, stops and alpha, then returned. The middle swatch switched hue with appearance. Its half-opacity light composite had the largest mean error. Color errors are absolute RGB channel differences on a 0–255 scale.
- **Image.** The [same coastline](../../interaction/images/results.json) moved through center, leading, trailing, unclipped, Regular glass and restored states. Checks include intrinsic 1× and 2× sizes, fit, fill, source landmarks, two template opacities, glass over stationary artwork and exact restoration. The bitmap score excludes the glass tile while the lens is visible.
- **Motion.** These primitives have no independent spring. The tests follow geometry, anchor and alpha changes at the settled states. A [separate clipped motion replay](../../interaction/shapes/motion/mac/results.json) compared the moving background and foreground stripes under continuous panels and capsules. It checked 7,011 lens phases in 779 Mac frames. Linux and Windows use six clipped positions per configuration. This does not establish display latency or matching animation curves.

## Desktop accessibility

The [shape](../../../crates/glassloom/src/shape.rs), [image](../../../crates/glassloom/src/bitmap.rs) and [color](../../../crates/glassloom/src/gradient.rs) paint methods give keyboard and semantic ownership to the host. The grader checks for unwanted peer registration, focus handles and event handlers. Each standalone desktop example has a single non-tab-stop root. Linux and Windows drove the state sequence with C. Mac comparison captures used scripted state changes and mouse probes.

On macOS 27.3.1 (26C91), a fresh external AX client inspected each initial light window without sending keys. Both [SwiftUI](mac/shapes-swiftui.json) and [Glassloom](mac/shapes-gpui.json) put focus on the window. The [bitmap](mac/images-gpui.json) and [swatch](mac/gradients-gpui.json) scenes agreed. No artwork had a child action or focus stop. The Rust windows exposed the standard title bar buttons. The SwiftUI bitmap uses `Image(decorative:)`. An informative image needs a labeled host.

### Linux

The [AT-SPI replay](../../../ports/linux/canvas_access.py) opened each example on Debian GNU/Linux 13 ARM64 with [Mesa 25.0.7 llvmpipe](linux/light/x11-1/shapes/vulkan.txt). X11 and Wayland ran at 1× and 2× in both appearances. In 24 isolated windows, Tab left every pixel unchanged. Pressing C changed the board to tall shapes, top-left alignment or shifted gradients. All 72 trees exposed a focused frame with no child or action. [Shape roles](linux/light/x11-1/shapes/tree.json) · [Bitmap roles](linux/dark/wayland-2/images/tree.json) · [Swatch roles](linux/light/wayland-1/gradients/tree.json)

The first two shape states kept the original fills and implicit capsule pixels. On both backends the wide Regular circular capsule's inner 2 pt rim error at 2× fell from 18.491 to 5.528 in light mode and from 12.154 to 4.762 in dark mode. The circle went from 14.813 to 9.022 and from 8.309 to 3.545 respectively. The [fresh dark artwork](linux/dark/wayland-2/images/initial.png) changed only along the first 1 pt of the full-strength template. That strip still differs from SwiftUI by 32.108 levels at 2×, down from 40.229. The whole template averages 1.135. Edge sampling remains open.

The archived shape, image and gradient captures identify the software Vulkan adapter and scale without the host OS build. A [separate adaptive-color host](../../interaction/palette/linux/results.json) verified AT-SPI channel names, values and focus during 320 edits and intermediate states across eight Linux configurations.

### Windows

The [Windows Server 2022 run](https://github.com/cloakyard/glassloom/actions/runs/52280425891) used [build 20348 at 96 DPI](windows/environment.json). We checked the downloaded `windows-drawing` archive from revision `1b6c6ae0c` against SHA-256 `ddd9029077674e2a68321ede90b6b5c921e9458aa9aa4b59fc4d977c2deb2eb2`. In both appearances the [external UI Automation client](../../../ports/windows/read-controls.ps1) queried the exact window handle captured for every frame.

All 62 [shape](windows/shapes-light/observations.json), [bitmap](windows/images-light/observations.json) and [gradient](windows/gradients-light/observations.json) observations kept focus on the enabled window, with no child controls or interactive patterns. Tab preserved all six initial images pixel for pixel. The C key advanced the boards, and 21 pointer probes in each appearance matched SwiftUI. The [grader](../../../scripts/verify-windows-drawing.py) also checked restoration, clipping, swatches and template edges against the original thresholds.

The representative scope covers the four circular-corner primitives, adaptive sRGB swatches and decorative images. The earlier [dark-mode comparison](windows/shapes-dark/results.json) missed two limits. The ellipse border reached 88.81% overlap against 88.89% required. A [Windows 11 ARM replay](../ellipse-stroke/README.md) passed both ellipse backgrounds at 96 DPI, with 89.37% on dark. The system appearance stayed fixed during the palette change. The compact continuous gray rim scored 5.044 against a target below 4.429. Higher Windows scale factors, Narrator output and physical display timing still need verification.

```sh
for theme in light dark; do
  python3 scripts/verify-windows-drawing.py "$theme" --capture evidence/verification/shapes/windows --check-recorded
done
```

## Web controls

The [replay](../../../site/scripts/test-shape-parity.mjs) ran the production layout and drawing pages in headless browsers on macOS 27.3.1 (26C91). [Chromium 161](web/chromium/light/trace.json) and [WebKit 27.2](web/webkit/dark/trace.json) used WebGPU. [Firefox 162](web/firefox/light/trace.json) used WebGL 2. The test rejects opaque fallback. It recorded 36 center taps and 36 keyboard activations, checked backward traversal, and measured the visible ring on all four sides of each of the four named shapes in both appearances. WebKit used Option-Tab. Chromium and Firefox used Tab.

All three engines exposed named host buttons. Switching artwork with the arrow keys replaced the named image and sent the next Tab to the relevant options. Tapping Reset restored the swatch board. Chromium's browser accessibility tree also confirmed six focusable buttons and one non-focusable image for each board. These are simulated inputs. Physical touch and mobile browser timing remain open.

The extra Web glass row uses strength 0.6. SwiftUI uses Regular. The table scores their silhouettes. The light circular cap and circle differed at the rim by 14.569 and 17.952 levels respectively. Matching material strength and testing edge highlights on moving content remain separate optical work.

## Repeat

Run the saved comparison from the repository root with NumPy and Pillow installed. Use `--supplemental` when the existing desktop suites have already run.

```sh
python3 scripts/verify-shape-parity.py
python3 -m unittest discover -s scripts -p 'test_shape*.py'
python3 -m unittest discover -s scripts -p 'test_bitmap.py'
python3 -m unittest discover -s scripts -p 'test_gradients.py'
```

For a fresh light Mac accessibility run, grant the terminal Accessibility access and use the output directory printed by the capture command.

```sh
cargo build --locked -p glassloom --example shapes --example images --example gradients
scripts/check-canvas-access
python3 scripts/verify-shape-parity.py --mac-ax-only --mac-ax-dir target/canvas-access.RUN
```

To repeat the Linux run, prepare the image and the shared example cache using `scripts/compare-linux --shapes`, `scripts/compare-linux --images` and `scripts/compare-linux --gradients`. With those binaries available, `scripts/check-linux-canvas-access` mounts the build cache read-only, runs 24 private desktops in sequence and grades the results. Use `python3 scripts/verify-shape-parity.py --linux-only` to check the saved run.

With the site built, Playwright browsers installed and the production site served locally, repeat the browser checks.

```sh
SITE_URL=http://127.0.0.1:4321 node site/scripts/test-shape-parity.mjs target/shape-web
python3 scripts/verify-shape-parity.py --web-only --web-dir target/shape-web
```
