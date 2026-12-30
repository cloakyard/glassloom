# Windows nested menu replay

A single move from Style to Weight now opens the third panel even if the pointer stops before the second panel’s labels appear. On December 30, 2026, Windows 11 ARM64 build 26300.10251 ran the [menu example](../../../../crates/glassloom/examples/menu.rs) at 96 DPI in UTM 5 on an M2 Max running macOS 27.3.1. The [driver](menu.ps1) focused Layers through UI Automation, injected mouse and keyboard events, and captured only the 640 × 340 px app client. Windows used dark app appearance throughout.

| One jump to Weight | [Before hover fix](current/run.json) | [After hover fix](cow/run.json) |
| --- | --- | --- |
| Short pause | [94 ms, closed](current/hover-75.png) | [79 ms, open](cow/hover-75.png) |
| Near the label reveal | [158 ms, closed](current/hover-150.png) | [160 ms, open](cow/hover-150.png) |
| Settled | [491 ms, open](current/hover-470.png) | [489 ms, open](cow/hover-470.png) |

The times are measured waits on Style before the jump. The driver then held the pointer still for 1,060 ms. On the [fixed build](cow/hover-150.png), UI Automation exposed Fine, Medium and Heavy, and the pixels matched the settled control in all three cases. Earlier short jumps left focus on the Style menu and never exposed those rows.

## Tint and direction

| Comparison | First view | Second view |
| --- | --- | --- |
| Before and after tint | ![Solid gray ancestors](before/grandchild.png) | ![Tinted ancestors with Fine active](cow/grandchild.png) |
| Teal and light backdrops | ![Mirrored teal menu](rtl/grandchild.png) | ![Mirrored adaptive menu over light content](bright/grandchild.png) |

The [SwiftUI reference](../retina/README.md) used macOS 27.3.1 at 2×. The Style face changed by **+19, +14, +13** in median RGB as focus entered Ink. Windows changed by +22, −58, −77 before the tint change and **+22, +13, +11** afterwards, including the mirrored case. The [opaque control](opaque/child.png) retained solid RGB 75, 75, 75. On the bright alternate backdrop, adaptive material switched to dark lettering, and the parent darkened by 24, 24, 25 levels. That case tests a different host color and has no direct SwiftUI pair.

Both Windows disclosure centers moved from 12 to 18 px inside the trailing edge. The Style inset measured 18.75 pt in SwiftUI. We compare the inset because the Windows Style and Ink rows are 143 and 95 px wide, compared with 147.5 and 96 pt in SwiftUI. All measured rows are 24 px high at 1×. In right-to-left layout both chevrons point left and both panels open on the left. The example retains English labels.

The six runs each passed [14 keyboard checkpoints](../retina/after.json), including preview, entry, back, skipping disabled commands, Return, reopening, typing **so** and Escape. Each run chose Heavy exactly once. Six saved keyboard frames match pixel for pixel across the hover fix. The [results](results.json) preserve a separate timing diagnostic. After Down on Depth contours, the fixed build reached 10% and 90% of the settled Style preview’s RGB change at 422 and 472 ms. This includes the deliberate preview delay. Only two of six captures recorded at least three distinct intermediate levels. Guest timing and sampling density limit fluidity comparisons. These tests do not establish exact animation parity, physical input latency, other DPI behavior or Narrator speech.

## Regrade and repeat

Run `python3 evidence/verification/menu-native/windows/verify.py` with NumPy and Pillow. Each `run.json` maps checkpoints to UI Automation states. A control records enabled, focused, x, y, width and height. Each row of `preview.png` holds 20 × 19 RGB samples from the adjacent panel at four-pixel spacing. The grader checks the first and last samples against full frames and projects each intervening sample onto the change between them.

For fresh results, build the indicated revisions in disposable checkouts using `scripts/build-windows-arm64 -o target/example.zip menu` with Rust 1.101.0 and LLVM-MinGW 20261215. Extract the example under the names below in one Windows directory. The cases use the same menu implementation as the corresponding revisions.

| Cases | Executable | Source |
| --- | --- | --- |
| before | before.exe | `ca2de65dc` before tint |
| current, opaque | menu.exe | `894a5b082` with tint, before stationary hover |
| rtl, bright | mirror.exe | `894a5b082` with the [example-only direction and backdrop patch](rtl.patch) applied using `git apply` |
| cow | cow.exe | `e1276a2ab` with shared command trees and stationary hover handling |

Use a clean interactive English Windows test desktop at 96 DPI with no competing input. The run uses normal motion and transparency. The two recorded batches used the same driver with separate output directories and were combined by case name.

```powershell
.\evidence\verification\menu-native\windows\menu.ps1 -Examples .\target\examples -OutputDirectory .\target\raw -Cases before,current,cow,opaque,rtl,bright
python evidence/verification/menu-native/windows/verify.py --compact target/raw target/replay
```
