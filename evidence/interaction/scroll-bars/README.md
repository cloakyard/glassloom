# Pinned palette and inspector

The [SwiftUI window](../../../reference/interaction/ScrollBars.swift) and the [public example](../../../crates/glassloom/examples/scroll_bars/scene.rs) show 48 samples in a 720 × 400 pt client area. The bars take 56 pt at the top and 44 pt at the bottom. The controls stay pinned while the samples pass underneath.

## Reading the frames

| Action | What to look for |
| --- | --- |
| Start, center and end | The first row starts at 56 pt, the centered row spans 186–226 pt and the last row ends at 356 pt. |
| Soft, hard and hidden | Follow the background above and below the controls. Sample 17 stays centered. |
| Select, covered and inspect | A click on Sample 17 followed by a click over a covered row leaves the inspector swatch green. |
| Drag, Left, Right, Home and End | The width moves from 200 to 240, 248, 240, 164 and 280 pt. |
| Escape, reopen and Done | The width returns at 280 pt. Linux reports keyboard focus back on Details after each dismissal. |
| Mirrored drag | The inspector moves to the left. The drag narrows it from 280 to 228 pt. |
| Horizontal | Two 96 pt bars bound a 528 pt strip of 120 pt columns. The final item stops at the inside edge of the right bar. |

The SwiftUI sequence measures the vertical anchors, background styles and ideal inspector width. It opens the inspector from the first row. The Glassloom sequence keeps the selected row in view and also exercises resizing, keyboard input, explicit opacity and horizontal scrolling. Only the Linux sequence operates the slider, switch and edge-style button inside the inspector. It also delivers wheel steps over pinned controls, checks a 69 pt displacement and reverses each step for a lazy stack and two eager stacks.

## What changed

In the [failed Windows drag](before/windows/drag.png), the red swatch in the inspector shows Sample 16. The [corrected drag](windows/light/drag.png) keeps Sample 17. The old grab strip sat below the second pane in paint order, letting a row receive the press. The shared splitter now registers its full seven-point target after both panes. The same problem was observed on [Mac](before/mac/drag.png) and [1.5× X11](before/linux/drag.png).

On the Mac reference, Reduce Transparency and Reduce Motion were on. At the centered position, the soft, hard and hidden backgrounds were identical in the sampled columns. The [original Mac implementation](before/mac/middle.png) covered them with a solid strip. The corrected behavior leaves the content visible and gives each control its own solid backing. Explicit app opacity remains available. This recording cannot establish the normal-transparency blur profile.

## Measurements and reproduction

The [Mac](mac/results.json), [Linux](linux/results.json) and [Windows](windows/results.json) reports measure painted row boundaries against the [native frames](swiftui/light/frames.json). The largest difference was 0.4 pt on 1.25× X11. The other eleven runs matched all six measured row boundaries. For each background the report measures the mean absolute RGB difference from Hidden in a strip from x = 150 to 210 pt across both bars. This measures how much the effect changes the backdrop within one renderer. It is independent of the native geometry comparison.

- Linux used Mesa llvmpipe on Xvfb at 1×, 1.25×, 1.5× and 2× in light mode and private Sway sessions at 1× and 2× in both appearances. The four black first readbacks on X11 are retained separately. The 47 settled frames per run include [AT-SPI roles, focus and values](linux/wayland/light/1/tree.json). The [driver](../../../ports/linux/scroll_bars.py) uses a private display and accessibility bus.
- [Windows Server 2022](https://github.com/cloakyard/glassloom/actions/runs/49282210923) ran the D3D11 example at 96 DPI in both appearances. Each run has 31 frames and [window observations](windows/light/observations.json).
- [Glassloom on macOS](https://github.com/cloakyard/glassloom/actions/runs/49282938570) ran on Apple silicon at 1× with the [same accessibility preferences](mac/light/conditions.json). The grader excludes the 32 pt title bar from each of the 31 frames per appearance. Both edge differences from Hidden measured zero.
- [SwiftUI on macOS 26.7.3](https://github.com/cloakyard/glassloom/actions/runs/49278795065/attempts/2) recorded nine states per appearance at 1×. The native geometry callbacks and the rendered swatches are checked independently.

Run these commands from the repository root with Pillow and NumPy installed.

```sh
python3 scripts/verify-scroll-bars.py
python3 scripts/measure-scroll-bars.py
```

To record again, run `./scripts/compare-scroll-bars-linux` in the prepared Linux environment or use the [desktop workflow](../../../.github/workflows/scroll-bars-runtime.yml). It replays the [same steps](../../../ports/scroll_bars.steps) in GPUI on macOS and Windows. Run `python3 scripts/measure-scroll-bars.py --write` after reviewing replacement recordings.

Still open are ordinary-transparency SwiftUI edges, native resize and focus traces, compact inspector presentation, live voice output and physical GPU timing.
