# Calendar Help on the Web

The [earlier package](before.json) opened Help immediately with mouse or keyboard input. Escape hid the dialog in one step. The [new package](results.json) fades the dialog in, reverses on Escape or a backdrop press, and resumes from its current opacity if Help opens again. The launcher keeps its full hit area. The [SwiftUI and native Glassloom study](../../help-routing/motion/README.md) used the same Calendar help action.

## Held button on glass

| Renderer | Pointer at rest | Held | Released | Change on hold |
| --- | --- | --- | --- | ---: |
| WebGPU | ![Resting Help](webgpu-rest.png) | ![Pressed Help](webgpu-held.png) | ![Help after release](webgpu-open.png) | −19.85 |
| WebGL 2 | ![Resting Help](webgl-rest.png) | ![Pressed Help](webgl-held.png) | ![Help after release](webgl-open.png) | −19.85 |

The SwiftUI reference strip shows the same three states. Its change on hold was −22.85.

![SwiftUI Help at rest, held and released](../../help-routing/motion/swiftui/faces.png)

The [hardware replay](faces.json) used headless Chromium on an M2 Max with Apple Metal 3 WebGPU and ANGLE Metal WebGL 2. Both captures used a white backdrop, 2× output and a mouse over a centered opener. Two runs produced the same six PNGs. The [driver](../../../../site/scripts/test-help-faces.mjs) checked that the live surface exposed a 12 px lens radius, changed its pressed state on hold and opened only on release. During the reveal, Done owned focus. Escape immediately closed the modal and restored focus to Calendar help.

The comparison uses mean RGB values on a 0–255 scale in a ring from 6 to 10 px around the center. Pixels darkening by at least eight levels covered a 24 × 24 bounding box in all three renderings. The ring returned within one level of its initial value after release. The Web button was lighter at rest, with a darker question mark and more visible rim and shadow. The native strip was sampled every other vertical point. The Web crops use CSS pixels.

## Timing, focus and interruption

| Standard desktop input | Entry, 10–90% | Escape, 90–10% |
| --- | ---: | ---: |
| SwiftUI | 117 ms | 75 ms |
| Chromium 161.0.8219.4 | 116 ms | 83 ms |
| Firefox 162.0.1 | 117 ms | 83 ms |
| WebKit 27.2 | 116 ms | 84 ms |

The SwiftUI study measured change in screen pixels. The [browser replay](../../../../site/scripts/test-help-motion.mjs) sampled the dialog's computed opacity on animation frames. These intervals indicate the pace of the main transition. They do not establish equal rendering latency or physical frame delivery.

The paired replay used headless Playwright on macOS 27.3.1 (26C91) on December 30, 2026. It compared extracted packages `glassloom-bb3c45027b4ebce3` and `glassloom-7bcbf0443f2b496a`. Each browser used a 688 × 484 light desktop and a dark 390 × 844 viewport with emulated touch, with and without Reduce Motion. The face in this timing fixture uses the solid fallback. The hardware appearance check above uses a separate live surface.

- A 230 ms mouse hold tinted the face without opening the dialog. The target stayed 24 or 44 CSS px across. In Chromium an additional held emulated touch lifted the 44 px face to 60.34 px. With Reduce Motion it stayed at 44 px.
- Escape after a requested 90 ms interrupted the next opening. Reopening immediately retained 45.5–64.7% opacity in all six ordinary motion profiles. Each dialog then settled at 306 × 222 CSS px. Done dismissed it once. All six reduced motion profiles skipped the transitions.
- Escape during held Space prevented activation on release. Holding Enter never activated the newly focused Done button. On each dismissal the driver checked expansion state, pointer hit testing, restored focus and whether the former Done button could reclaim focus.
- The [controller](../../../../ports/web/popover.mjs) uses the native Glassloom resting curve with 195 ms entry and 135 ms interactive exit. The existing anchored touch reveal remains 400 ms. Focus returns immediately while a closed dialog can finish painting inertly. Done, programmatic dismissal and teardown remain immediate. Embedded editors and frames skip the exit. A caller-supplied spring keeps the existing presentation behavior.

Each loading sample records elapsed milliseconds, pressure and face width. Entry and exit pairs record elapsed milliseconds and opacity. Desktop fallback pressure first reached 80% at 96–98 ms. SwiftUI first reached 80% of its measured pixel change at 17 ms. Comparing the live glass press onset needs matched frame captures. Web also differs from SwiftUI in Done timing and interruption behavior. The wider [routing and accessibility study](../README.md) covers guide navigation, disabled links, keyboard traversal and simulator targets. Physical touch, held touch outside Chromium and spoken feedback remain open.

## Returning a dialog to its host

The [host replay](hosts.json) compares `glassloom-7bcbf0443f2b496a` and `glassloom-787111effd5d1257` on the same Mac, browsers and viewports with standard motion. Each case calls the public controller to open Help, then uses the Escape key. The driver records the dialog box before dismissal, the first state seen by `onClose` and whether the host's lock survived. Boxes use CSS pixels in left, top, width, height order.

- A translated parent moved the old fading panel 82 px right and 74 px down on desktop, or 94 px down in the touch viewport. Closing a native modal returns its fixed positioning to the host's coordinate system. The controller now checks the displayed box once at that handoff. If an edge or dimension changes by over half a CSS pixel, the dialog disappears before painting at the wrong location.
- With an ordinary parent the 135 ms fade stays in place. When `onClose` sets `dialog.inert = true`, both animation completion and immediate controller teardown preserve that lock. All six browser and viewport combinations previously lost it. Focus returns to Help at dismissal in either layout.

## Repeat

Use Python with Pillow for the [grader](../../../../scripts/verify-help-motion-web.py). Set `WEB` to the extracted glassloom-web directory. The live browser replay uses the site's Playwright installation.

```sh
python3 scripts/verify-help-motion-web.py
node site/scripts/test-help-motion.mjs "$WEB" > target/help-motion.json
python3 scripts/verify-help-motion-web.py --web target/help-motion.json
```

For a fresh hardware comparison, use a Mac with both GPU APIs available in headless Chromium. The script creates a new directory for the images.

```sh
node site/scripts/test-help-faces.mjs "$WEB" target/help-faces
python3 scripts/verify-help-motion-web.py --web target/help-motion.json --faces target/help-faces
```
