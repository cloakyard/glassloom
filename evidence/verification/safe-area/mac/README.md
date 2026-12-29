# Resizing horizontal bars on Mac

The first item now stays at the logical leading edge. After scrolling, changing the bar widths preserves the offset from the physical left. A jump to a named item takes precedence. The [shared implementation](../../../../crates/glassloom/src/collection.rs) also mirrors the visible range and child positions so a partially clipped row keeps its original index.

| Item 8 after centering | Before resizing | Leading grows 32 pt and trailing grows 24 pt | Center again after trailing returns |
| --- | ---: | ---: | ---: |
| Left to right | 136 pt | [168 pt](ltr-items-expanded.png) | 152 pt |
| Right to left | 136 pt | [160 pt](rtl-items-expanded.png) | 120 pt |

These positions are the left edge of the 48 pt item, measured from the left of a 320 pt viewport. The two [SwiftUI](../swiftui/rtl.json) directions and both GPUI collection modes agreed in all 64 states. Previously, the desktop API could place the start bar only on the left. Use `.layout_direction(GlassLayoutDirection::RightToLeft)` to put it on the right. In an eager subtree, arrange the child stack with `.flex_row_reverse()` as well.

## Measurements

The [probe](../../../../reference/interaction/SafeArea.rs) ran in hidden GPUI windows on an Apple M2 Max with macOS 27.3.1 (26C91), 2× scale, Light appearance, regular contrast and transparency. The inspector simulated activation. Each direction followed the [SwiftUI sequence](../README.md) using 24 rows. SwiftUI used Light for left to right and Dark for right to left. The test compares the same fixed sRGB swatches in both.

- The [recording](frames.json) includes all 24 frames in an eager stack and exactly the intersecting tracks in a lazy stack. Both bars and every rendered track matched the expected positions at each step.
- The [grader](../../../../scripts/compare-safe-area.py) converts the native frames to sRGB, excludes the two controls and 1 pt along each inner edge, then compares every remaining Metal pixel. All 5,173,248 pixels matched within one channel level.
- The probe sent a mouse click to End then Start. It focused Start, pressed Space, advanced focus and pressed Space again. All 256 actions reached the expected control. Eager movement used wheel events over the left bar. The lazy reader used explicit jumps.

This verifies inset geometry, culling, row pixels and button routing at the recorded positions. It does not grade the control material, continuous presentation timing, speech or physical touch. The [existing vertical study](../../../interaction/scroll-bars/README.md) covers top and bottom anchors.

## Run again

Use Python with Pillow and NumPy for the archive. For a fresh capture, use a 2× Mac with a logged-in Metal session and the repository Rust toolchain. The capture uses the existing isolated inspector workspace. Choose a new output directory.

```sh
python3 scripts/compare-safe-area.py
python3 scripts/compare-safe-area.py --capture target/safe-area-desktop
```
