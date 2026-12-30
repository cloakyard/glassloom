# Capture in the Windows notification area

**Representative verification.** On December 30, 2026 the [Lightbox example](../../../crates/glassloom/examples/lightbox/scene.rs) ran on Windows 11 ARM64 build 26300.10251 at 96 DPI in UTM 5 on an M2 Max running macOS 27.3.1. Two runs produced byte-identical JSON and action logs. Five notification clicks per run exercised the system callback. The earlier [desktop replay](../../interaction/lightbox/README.md) used the toolbar and shortcut.

The [driver](../../../ports/windows/status-windows.ps1) opened Show Hidden Icons in Explorer using UI Automation. Before each pointer press it identified the Capture button and used `Shell_NotifyIconGetRect` to verify that the center belonged to the running example’s window and icon ID. It checked that Lightbox was in front before sending keyboard input and at every recorded state. It never sent the application a tray callback directly.

| Tray input and keys | Observed behavior |
| --- | --- |
| Left-click, Down, Return | The scanner enabled only Scan Document. Down skipped Take Photo. Return added one Field record and focused Capture. |
| V, right-click, Space, Escape | The panel focused Next device. Space switched to Tablet. Escape dismissed and focused Capture. |
| V, right-click, Down twice, Return | Down skipped the disabled Scan Document. Add Sketch added one Contour study and returned focus. |
| D, left-click, Down, Return, Escape | All three commands stayed disabled while offline. No action fired. Escape dismissed the menu. |
| Right-click, then close the owner | The example exited with its menu open. The system no longer returned bounds for the registered icon. |

The [14 states](session.json) record enabled and keyboard focus flags for each named control. The [action log](actions.tsv) records registration, device, style changes and import count. The imports use local sample data. The [Mac comparison](../status-mac/README.md) uses a detached menu and panel. Windows activates the owning window and opens its existing Glassloom surfaces there.

The [appearance and motion comparison](motion/README.md) pairs SwiftUI with the Windows menu and panel. It also covers held input, dismissal, row drags, restore from minimized and recovery after removing the example’s icon. The [source-change replay](reconnect/README.md) checks cancellation when a device disconnects and reconnects while the pointer stays down. All runs used injected mouse and keyboard input. A full Explorer restart, other DPI settings, Narrator speech and real device transfer remain untested.

## Repeat

Use an isolated English Windows 11 desktop at 96 DPI, with the notification overflow closed and a fresh output directory. Keep the test desktop unlocked and free of other input. In a [prepared checkout](../../../docs/integration.md), run the following commands from the repository root.

```powershell
cargo build --locked -p glassloom --features windows-glass --example lightbox
.\ports\windows\status-windows.ps1 -Examples .\target\debug\examples -OutputDirectory .\target\tray
python scripts/verify-status-windows.py target/tray
```

To check the stored observations, run `python3 scripts/verify-status-windows.py` on any platform.
