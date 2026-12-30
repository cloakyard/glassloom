# Desktop controls in Lightbox

[Lightbox](../../../crates/glassloom/examples/lightbox/scene.rs) runs the same [39 steps](../../../ports/lightbox.steps) on six desktop configurations. The scanner supplies a sample page, the tablet supplies a sketch or photo, the camera supplies a photo and Offline has no actions. The page and sketch are generated locally. The photo comes from the Fieldwork example. The sample never requests a camera permission or transfers a file from a device.

| Recording | Desktop | Activation and observations |
| --- | --- | --- |
| [Mac](mac/results.json) | macOS 26.7.3, 1×, Aqua, Reduce Motion and Reduce Transparency on | AppKit status item registered. The window stayed key and active. |
| [Windows](windows/results.json) | Windows Server 2022, 96 DPI | Windows registered a notification icon. The client area stayed at 680 × 456. |
| [Linux](linux/results.json) | X11 and Wayland at 1× and 2× | A private StatusNotifierWatcher received the registration. The test sent Activate and ContextMenu to the registered item. AT-SPI recorded the focused control and available commands. |

The [desktop run](https://github.com/cloakyard/glassloom/actions/runs/49466141582) supplied the Mac and Windows captures. Both use the in-window trigger and the A shortcut to exercise the same controller as the platform callback. Later [Mac](../../verification/status-mac/README.md) and [Windows](../../verification/status-windows/README.md) studies clicked the actual status item with injected input. On Mac the detached menu and panel preserve the active app. Windows activates the owning window. Physical input, native toolbar customization, screen reader speech and comparisons on other displays remain open.

## Linux dependency check

On December 29, 2026 the [Linux lockfile](../../../ports/linux/Cargo.lock) moved to zbus 6.10.0 and 5.19.2. A fresh ARM64 container run used Rust 1.101.0, X11 at 1× in Light, software Vulkan, a private D-Bus session and a test StatusNotifierWatcher. The [39-frame replay](linux/zbus-6.10.json) matched the original [actions](linux/x11/1/actions.tsv) and [tray calls](linux/x11/1/status.tsv) byte for byte. All focus observations and imports matched. The areas of changed pixels differed but passed the [grader](../../../scripts/verify-lightbox.py). This run covers one Linux configuration. The previous Wayland and 2× results above are separate.

All 517 Linux library tests passed, including the [share portal test](../../../crates/glassloom/src/share/linux/tests.rs) for chooser requests, cancellation, errors and retained draft fields. With the Linux build dependencies installed, run the suite in a private session.

```sh
dbus-run-session -- cargo test --locked --manifest-path ports/linux/Cargo.toml --lib
```

## What to inspect

- Compare scanner, scan-focus and scanned. Down skips Take Photo, Enter imports Field record and the menu closes. In the offline state, Down leaves every item unselected.
- In details, moved and moved-click the Sidebar action still controls Sources after moving next to Inspector. Removing the item keeps the import. Its replacement, Clear, removes that import. Restoring the layout returns Sidebar to its original position.
- In panel, done-focus, wrapped and reverse, Tab and Shift-Tab cycle only between Next device and Done. The panel uses the shared popover with a 0.72 backing over the board. A click outside and Escape both leave Contour study intact. The final import adds Delta survey.
- Each actions.tsv records registration, action name, device, layout and import count. On Linux, status.tsv identifies the two calls over D-Bus. The verifier checks the visible menu, panel, artwork, toolbar and selection changes separately from the event trace.

## Repeat the checks

Run `python3 scripts/verify-lightbox.py` from the repository root to recheck the archive. Use `scripts/compare-studio-linux --lightbox` for a fresh Linux replay or `python3 scripts/verify-lightbox.py --desktop PATH` on a Mac or Windows recording from the desktop workflow. Review changed captures before regenerating reports with `--write`.
