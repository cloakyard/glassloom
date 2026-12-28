# A layout change during a press

If a host moves a button, checkbox or segmented picker while someone holds it, returning the control to its original position used to revive the press. Releasing could run a command, toggle the checkbox or commit a stale selection. The controls now retire the old contact when their layout bounds change. A fresh press works immediately.

On December 28, 2026, the [Mac inspector](../../../docs/agent-inspection.md#inspect-native-controls-on-macos) replayed **84 scenarios with 6,727 checks per run**. The same harness used the original controls from `1b6c6ae0c` and the updated implementation. [The report](replays.json) records 75 passes before and 84 after.

## First frame after moving 32 pt down

| Input | Before | After |
| --- | --- | --- |
| Drag from Near to Far | ![Far is shaded and its divider is missing](range-before.png) | ![Near stays selected and the divider returns](range-after.png) |
| Hold and slide over Soundings | ![The button is still expanded](command-before.png) | ![The lens has returned to its resting width](command-after.png) |
| Hold the checkbox | ![The box is still pressed](check-before.png) | ![The empty box is back at rest](check-after.png) |

All nine new scenarios move the host down and back before release. Each checks the original location, the first moved frame against the resting crop translated by 32 pt, the release and a fresh press. The original controls failed all nine. The updated controls matched all nine resting crops pixel for pixel, ignored all nine stale releases and accepted all nine retries exactly once. Ordinary pointer exit and re-entry still work on an unmoved face.

The [desktop segmented picker](../../../crates/glassloom/src/picker.rs) now paints the selection, press shade and dividers in the same pass as the track. This avoids allocating separate overlay elements. PNG hashes matched for all 206 frames of the 27 existing picker cases and all 108 existing checkbox frames. On the button, 204 of the 259 previous frames matched byte for byte. The button replays sample a moving lens with a live clock, so the remaining 55 frames need timing-aligned comparisons. The behavioral checks passed. These counts establish no frame-rate or latency improvement.

## Reproduce

Run in a logged-in macOS session with Metal and WindowServer.

```sh
python3 scripts/inspect-macos.py suite native/check --capture frames
python3 scripts/inspect-macos.py suite native/command --capture frames
python3 scripts/inspect-macos.py suite native/range --capture frames
python3 -m unittest scripts.test_inspect_macos.Inspection.test_relocated_controls
```

Each scene includes `mouse-relocate` and `touch-relocate`. The button and picker also include `touch-drag-relocate`. The picker adds `mouse-drag-relocate`. To repeat the baseline, use the same inspection harness in a temporary worktree with only `button.rs`, `checkbox.rs`, `picker.rs` and `touch.rs` in `crates/glassloom/src` taken from `1b6c6ae0c`.

The hidden 360 × 200 pt Metal windows ran on an Apple M2 Max with macOS 27.3.1 (26C91) at 2× in Light appearance, with standard motion, contrast and transparency. GPUI simulated activation, mouse input and direct contact. The [SwiftUI press comparisons](../../../docs/research.md#button-corners-and-drag-tracking) inform ordinary tracking. This study covers Glassloom's host update behavior. Matched SwiftUI relocation timing, physical touch, shared custom picker artwork and other platforms remain unverified.

## Wayland output scale during a press

The first tap on Normalize audio at (36, 68) sometimes left the checkbox at Mixed. A [Linux CI run](https://github.com/cloakyard/glassloom/actions/runs/52284518691) reported the lost action at 2×. In a controlled reproduction with the earlier controls from `f5c04fff8`, changing the Sway output from 1× to 2× during the press snapped the 128 × 21 pt row from y = 75 to 75.5. The enclosing 170 × 44 pt target stayed in place. The old comparison cancelled the tap, leaving zero callbacks when the test expected one.

Now the controls consider rounding only when the display scale changes. Each edge must stay compatible with the intersection of all previous half-pixel intervals during that press. Moving any edge at the same scale still cancels the gesture. Unit tests cover all four edges, multiple scale changes and a fresh press before the next paint.

On December 28, 2026 the pinned Linux port ran in a Debian ARM64 container with software Vulkan and simulated contacts, mouse and keyboard. All 86 steps on [Wayland](wayland.json) agreed at 1×, 2× and during the forced 1× to 2× change. [X11](x11.json) passed at 1×, 1.25×, 1.5× and 2×. This is a headless test. The original CI run used a separate GPUI build. A physical monitor handoff remains untested.

Run `scripts/compare-touch-wayland --targets` on Linux with Sway installed. It compares the live scale transition with the fixed 2× report before printing the two fixed-scale results. Use `scripts/compare-touch-x11 --targets` for the separate XInput comparison.
