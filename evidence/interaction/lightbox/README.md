# Desktop controls in Lightbox

[Lightbox](../../../crates/glassloom/examples/lightbox/scene.rs) runs the same [39 steps](../../../ports/lightbox.steps) on six desktop configurations. The scanner supplies a sample page, the tablet supplies a sketch or photo, the camera supplies a photo and Offline has no actions. The page and sketch are generated locally. The photo comes from the Fieldwork example. The sample never requests a camera permission or transfers a file from a device.

| Recording | Desktop | Activation and observations |
| --- | --- | --- |
| [Mac](mac/results.json) | macOS 26.7.3, 1×, Aqua, Reduce Motion and Reduce Transparency on | AppKit status item registered. The window stayed key and active. |
| [Windows](windows/results.json) | Windows Server 2022, 96 DPI | Windows registered a notification icon. The client area stayed at 680 × 456. |
| [Linux](linux/results.json) | X11 and Wayland at 1× and 2× | A private StatusNotifierWatcher received the registration. The test sent Activate and ContextMenu to the registered item. AT-SPI recorded the focused control and available commands. |

The [desktop run](https://github.com/cloakyard/glassloom/actions/runs/49466141582) supplied the Mac and Windows captures. Both use the in-window trigger and the A shortcut to exercise the same controller as the platform callback. A person still needs to click the menu bar item and notification icon, including after switching applications. The popover opens in its owning window. A detached status panel, physical hardware, native toolbar customization, screen reader speech and SwiftUI comparisons remain open.

## What to inspect

- Compare scanner, scan-focus and scanned. Down skips Take Photo, Enter imports Field record and the menu closes. In the offline state, Down leaves every item unselected.
- In details, moved and moved-click the Sidebar action still controls Sources after moving next to Inspector. Removing the item keeps the import. Its replacement, Clear, removes that import. Restoring the layout returns Sidebar to its original position.
- In panel, done-focus, wrapped and reverse, Tab and Shift-Tab cycle only between Next device and Done. The panel uses the shared popover with a 0.72 backing over the board. A click outside and Escape both leave Contour study intact. The final import adds Delta survey.
- Each actions.tsv records registration, action name, device, layout and import count. On Linux, status.tsv identifies the two calls over D-Bus. The verifier checks the visible menu, panel, artwork, toolbar and selection changes separately from the event trace.

## Repeat the checks

Run `python3 scripts/verify-lightbox.py` from the repository root to recheck the archive. Use `scripts/compare-studio-linux --lightbox` for a fresh Linux replay or `python3 scripts/verify-lightbox.py --desktop PATH` on a Mac or Windows recording from the desktop workflow. Review changed captures before regenerating reports with `--write`.
