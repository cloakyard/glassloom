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

## Where the blue focus ends

On December 30 the [same Windows driver](menu.ps1) recorded a fresh pair on Windows 11 ARM64 build 26300.10251 in UTM, at 96 DPI in dark appearance. The two runs used the same executable, with the second requesting opaque glass. The [contact comparison](contact/results.json) passed all 28 keyboard stops, three stationary hover jumps and four panel contacts. Both disclosure centers measured 18.5 px from the trailing edge. The six opaque keyboard frames also present in the earlier study matched pixel for pixel.

When Style or Weight opens its submenu, the [panel edge](../../../../crates/glassloom/src/menu/surface.rs) picks up blue from the active row. The original blue mask included the first column of the new panel. In the Style frame the last pixel inside the selected row at x = 238 measured RGB 0, 97, 204 at its center. The next pixel at x = 239 held a median of 28.5, 126, 195 across the six central rows. That pixel belongs to the submenu, whose left edge is x = 239 according to UI Automation.

| Active command | Original blue width | Saturated blue width | UI Automation width | First submenu column change in RGB |
| --- | ---: | ---: | ---: | --- |
| Style | 144 | 143 | 143 | −22, −4, +47.5 |
| Weight | 96 | 95 | 95 | −22, −4, +47 |

The [selection color](../../../../crates/glassloom/src/menu.rs) has zero red in this fixture. A black shadow preserves that channel, while the tinted submenu still transmits red from the teal background. The verifier measures the saturated selection independently of UI Automation, then requires exact agreement with the reported rectangle. It keeps the original test on all historical frames and on the new frames without a highlighted parent. For the two previews it records both measurements and tests the contact against the frame after entering the submenu, as in the [SwiftUI study](../visibility/README.md#where-a-selected-command-meets-a-submenu). The second child column and the opaque contacts must not change at those six rows. Sixteen negative controls reject one-pixel selection changes, missing, displaced or persistent tint, and tint on opaque glass.

The regular run reached 10% and 90% of the preview change at 433 and 483 ms. It recorded two intermediate levels, below the three-level timing diagnostic. The opaque run reached those points at 297 and 380 ms with five intermediate levels. The detector is specific to this fixture and does not establish timing parity or support for custom accents.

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

For the two updated contact cases use the same current ARM64 menu executable under both `cow.exe` and `menu.exe`. Use the desktop settings above. The [grader](verify.py) keeps the complete 640 × 340 RGB frames in compressed form, including the Weight preview, in keyboard order followed by any hover frames. The default offline command above checks both the original and updated archives.

```powershell
.\evidence\verification\menu-native\windows\menu.ps1 -Examples .\target\examples -OutputDirectory .\target\raw-contact -Cases cow,opaque
python evidence/verification/menu-native/windows/verify.py --compact-contact target/raw-contact target/replay-contact
```
