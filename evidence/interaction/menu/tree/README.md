# Navigating a three-level glass menu

The [Linux replay](../../../../ports/linux/menu_tree.py) drove Layers → Style → Weight in eight independent GPUI windows. Each passed 20 checkpoints. The highlighted rows matched the accessibility tree, and each window built one ordinary glass pipeline. The [example](../../../../crates/glassloom/examples/menu.rs) uses the public menu builder and the same glass lens at every level.

| Input | Observed behavior |
| --- | --- |
| Down twice, then Right | Skipped Currents, opened Style and focused Ink below disabled No fill |
| Down, then Right | Crossed a divider, aligned the child with Weight and focused Fine |
| Escape, then Left | Returned to Weight, then Style, without invoking a command |
| Return, Down, Right, Down, Return | Skipped disabled Medium and invoked Heavy once |
| Type “so”, Home, End, then “ss” | Highlighted Soundings, Depth contours, Reset view, then Soundings again |
| Press on Layers, drag from Style across Unavailable to Weight, release on Fine | Invoked Fine once, closed the panels and restored trigger focus |
| Stop over Soundings on a diagonal path toward the child | Closed Style and highlighted Soundings after the grace period |
| AT-SPI clicks on Layers, Style, Weight and Heavy | Invoked Heavy once and restored trigger focus |
| Click disabled Medium, hover Soundings, then click outside after reopening Style | Kept the count at three and removed stale child commands |

Each atlas shows rest, parent selection, child, grandchild, Escape, Left, keyboard selection, held drag, release, sibling hover, a pause over Soundings and outside dismissal. The JSON files beside each image retain command bounds, selection, availability, focus, descriptions, result text, frame hashes and the renderer trace.

| Display | Light | Dark |
| --- | --- | --- |
| X11 1×, opens right | [Frames](light/x11-1.png) | [Frames](dark/x11-1.png) |
| Wayland 1×, opens right | [Frames](light/wayland-1.png) | [Frames](dark/wayland-1.png) |
| X11 2×, opens left | [Frames](light/x11-2.png) | [Frames](dark/x11-2.png) |
| Wayland 2×, opens left | [Frames](light/wayland-2.png) | [Frames](dark/wayland-2.png) |

The window is 640 × 340 logical points. Both 2× runs put the trigger near the right edge. The grader checks row alignment, the space between panels, viewport bounds and the actual blue highlight pixels. The replay sends a pointer event 50 pt toward the child at the center height of the intervening row. The grader checks the recorded position against that sibling’s bounds. The replay waits 320 ms after reaching Weight and 400 ms after pausing on Soundings to catch delayed selection errors. On Wayland it excludes the known cursor area above Fine when checking the cleared backdrop after release.

The pinned AT-SPI adapter reports selected rows and the focused command but does not forward the expanded bit. Branch descriptions report expanded or collapsed. The [verifier](../../../../scripts/verify-menu-tree.py) checks those descriptions separately from focus. In both 1× X11 runs the first sample after two Down keys reported the root panel with no selected or focused row. A later sample reported Style as both focused and selected. The JSON preserves each first observation under `parent.early`. The other six windows reached the expected states at the first sample.

Regrade the saved runs or repeat them on Linux with Docker.

```sh
run=$(mktemp -d)
for theme in light dark; do
    python3 scripts/verify-menu-tree.py "evidence/interaction/menu/tree/$theme" "$theme" --check-recorded
    GLASS_APPEARANCE="$theme" ./scripts/compare-linux --menu --tree "$run/$theme"
done
```

These captures use synthetic input on Mesa llvmpipe. Native SwiftUI submenu parity, diagonal pointer tracking with a physical mouse, screen reader speech and hardware rendering remain open.
