# Capture from the Windows tray

The registered status menu now appears fully formed. In [Lightbox](../../../../crates/glassloom/examples/lightbox/scene.rs) on Windows 11 ARM64, the menu reached 90% of its final appearance 27 ms after either tray release. The [earlier build](before/events.json) spent 252 and 255 ms opening the same menu. A later **A** shortcut in the same window still revealed the menu over 252 ms.

| Surface | Open | Down arrow | Drag onto Scan Document |
| --- | --- | --- | --- |
| SwiftUI | ![SwiftUI menu](../../status-mac/motion/swiftui-menu/open.png) | ![SwiftUI keyboard selection](../../status-mac/motion/swiftui-menu/skip.png) | ![SwiftUI drag](../../status-mac/motion/swiftui-menu/dragged.png) |
| Windows | ![Tray menu](current/menu-open.png) | ![Windows keyboard selection](current/skip.png) | ![Windows held drag](current/dragged.png) |

Windows hosts both surfaces inside Lightbox. The 113 × 24 px blue selection matched the UI Automation row bounds during keyboard navigation, hover and drag. SwiftUI selected 119 × 24 pt in its detached menu. The Windows menu straddles light and dark content, with a lighter fill at the top. The [Windows panel](current/panel-open.png) includes more content than the [SwiftUI panel](../../status-mac/motion/swiftui-panel/open.png) and retains its popover animation.

| Surface | First open to 90% | Reopen to 90% | Escape 10–90% | Second Escape 10–90% |
| --- | ---: | ---: | ---: | ---: |
| [SwiftUI menu](../../status-mac/motion/README.md) | 62 ms | 67 ms | 125 ms | 125 ms |
| Windows menu, earlier | 252 ms | 255 ms | 0 ms | 0 ms |
| [Windows menu](current/events.json) | 27 ms | 27 ms | 0 ms | 0 ms |
| SwiftUI panel | 59 ms | 54 ms | 117 ms | 117 ms |
| Windows panel | 203 ms | 181 ms | 90 ms | 88 ms |

The Windows clock starts on mouse up. Explorer kept the menu and panel closed during the 325 ms left hold and the short right press. The [Mac reference](../../status-mac/motion/README.md) starts on mouse down. Zero span means no intermediate sample. Windows menu dismissal was abrupt and the panel opened more gradually than SwiftUI. These timings describe individual runs with different input paths and capture methods. They cannot establish a performance ranking.

Explorer owns dragging on the tray icon. After opening the menu, a held drag ending on disabled Add Sketch caused no import. A second drag out of Scan Document and back imported once. Right-clicking the icon with Lightbox minimized restored the owner. Down and Return imported once more. For recovery the [driver](../../../../ports/windows/status-motion.ps1) removed only the running example’s registration and sent `TaskbarCreated` directly to that window. It verified removal and replacement, used the replacement icon, and checked final removal on exit. Explorer stayed running.

## Regrade or repeat

Run `python3 evidence/verification/status-windows/motion/verify.py` with NumPy and Pillow to check both archives and the SwiftUI references against [the measurements](results.json). For a fresh run follow the [Windows setup](../README.md#repeat) and use a new output directory each time.

```powershell
.\ports\windows\status-windows.ps1 -Examples .\target\debug\examples -OutputDirectory .\target\tray-motion -Motion
python evidence/verification/status-windows/motion/verify.py --compact target/tray-motion target/replay
```

December 30, 2026 on Windows 11 ARM64 build 26300.10251, 96 DPI, UTM 5 on an M2 Max running macOS 27.3.1. The driver injected mouse and keyboard input and inspected UI Automation roles, bounds, focus and availability. It sampled a 336 × 200 px Lightbox region with the cursor excluded. Each row of `samples.png` holds one 84 × 50 RGB grid at four-pixel spacing with a timestamp in `times.json`. The grader measures interior RGB change along the line from the initial frame to the final one. Exact crops link the grids to recorded states. See the [limitations](../README.md) for remaining coverage.
