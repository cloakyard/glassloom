# Desktop shape input

The [Shapes study](../desktop-shape-masks/README.md) places three action buttons below a 480 × 640 pt drawing area. Click a shape or activate its button to increase its counter. The canvas uses the same Rust outline for pointer testing and drawing. A decorative contour adds no extra keyboard stop. The controls provide accessible names, focus and keyboard alternatives.

| System | Input and accessibility | States | Focus after Tab | Final counters in column order |
| --- | --- | ---: | --- | --- |
| [macOS 27.3.1 light](mac/states.json) | GPUI pointer and keys, AppKit AX, 2× | 27 | Concentric | 2, 3, 3 |
| [macOS 27.3.1 dark](mac-dark/states.json) | GPUI pointer and keys, AppKit AX, 2× | 27 | Concentric | 2, 3, 3 |
| [Windows 11 ARM 26300.10251](windows/states.json) | UTM, mouse, SendKeys and UI Automation, 96 DPI | 27 | Ellipse | 3, 3, 2 |
| [Ubuntu 26.10 ARM](linux/states.json) | UTM, X11, Xvfb, xdotool and AT-SPI, software Vulkan, 1× | 27 | Ellipse | 3, 3, 2 |

## Expected behavior

1. Press C ten times to visit the live masks, solid fills and two stripe positions. Return to page one with the same window, counters and focus. The full drawing area restored exactly in [light](mac/restore.png), [dark](mac-dark/restore.png), [Windows](windows/restore.png) and [Ubuntu](linux/restore.png).
2. Click a point outside the ellipse but within its bounding box. Click an interior point and press Space. Only the last two actions increment the ellipse.
3. Probe four corners of the uneven rectangle. Only the upper right and lower left activate. Press Space to repeat the focused action.
4. Miss the curved corner and click the center of the concentric shape. Press Space. Hold down inside the ellipse, drag outside it and release. The canceled gesture changes neither the counters nor focus.
5. Press Tab, then Space. The recorded Mac keyboard navigation setting leaves focus on the concentric button. Windows and Ubuntu wrap to the first button. Space increments only the focused counter.

The verifier checks all three enabled button roles and labels, exactly one focus owner, nonoverlapping bounds below the canvas and a single stable window at every step. The Mac run also checks the active native window and appearance. The guest results cover one appearance per guest. This replay does not test screen reader speech, touch, pen, native title bar corners or elapsed animation times.

## Reproduce

Use the [capture instructions](../desktop-shape-masks/README.md) for fresh platform input. Keep the normalized `states.json` and `restore.png` together for each host and the first live page alongside its other rendered masks. To recheck the stored captures and exercise the failure cases, run these commands at the repository root.

```sh
python3 scripts/capture-shape-masks.py --check-recorded
python3 -m unittest scripts.test_shape_actions
```
