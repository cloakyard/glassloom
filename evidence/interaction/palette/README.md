# Tint studio

[SwiftUI run](https://github.com/cloakyard/glassloom/actions/runs/49293597790) · [Mac and Windows replay](https://github.com/cloakyard/glassloom/actions/runs/49295556642) · [Study notes](../../../docs/research.md#anchored-popovers-and-live-color)

The SwiftUI capture includes nine host images per appearance and five additional child-window images. Read panel positions from the AppKit content rects in `frames.json`. Use the host images for the visible swatch. The child captures alone can omit the SwiftUI foreground. `color.json` confirms the system color panel was visible and allowed opacity.

The [shared input list](../../../ports/palette.steps) drives 40 frames in each of twelve Glassloom runs. Mac and Windows use both appearances at 1×. Wayland uses both at 1× and 2×. X11 uses light mode at 1×, 1.25×, 1.5× and 2×. Initial black X11 captures are retained as `start-first.png` outside the scored sequence. Linux used the software Vulkan renderer and a private accessibility bus. The recorder waits for the first swatch before starting the move. This sequence measures settled state.

The runtime recordings used the example at `4c9883cb`. The Linux capture also used the first-draw wait from `b4473393`. The later RTL correction in `70d5153f` affects a separate case where neither vertical side fits. The Rust placement test covers that case. In the recorded mirror case the anchor is close to the right edge, so both directions resolve to the left.

Run `python3 scripts/verify-palette.py` with NumPy and Pillow. The verifier checks all saved results against the images and traces. Each swatch rectangle is [left, top, width, height] in logical points. Each preview pair holds the median sRGB bytes over white and black. Every pixel in both 30 × 20 pt sample regions must be within one code value of the expected composite. Counter images must change only on Done and the deliberate Reset. Linux focus and channel assertions use the AT-SPI trees.

For new runs use `./scripts/compare-scroll-bars-linux --palette`, the **Popover and color picker runtime** workflow and the **SwiftUI popover and color reference** workflow. Check separate artifact roots with `--linux`, `--desktop` or `--swiftui`. After reviewing and replacing the recorded inputs, run `python3 scripts/verify-palette.py --write` to regenerate the summaries.
