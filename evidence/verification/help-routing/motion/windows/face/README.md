# Windows Calendar Help over a bright toolbar

**Partial.** In two runs on Windows 11 ARM64 build 26300.10251, the 24 px and 44 px controls opened only on release. UI Automation exposed the correct bounds and focus. The white question mark lost contrast over the bright toolbar while the guest used dark apps. The smaller button also missed the press area and Escape sampling checks.

The December 30, 2026 runs used UTM 5 on an M2 Max, 96 DPI, synthetic mouse, keyboard and UI Automation Invoke. Both used [the same binary](host.json) from revision `778a3d680`. Each strip shows hover, held press and release. The [Mac references](../../README.md) used macOS 27.3.1, Xcode 27.3 and a 2× display. The backgrounds differ.

| Face | Rest, held, released | Changed pixels above 6 levels | Approximate contrast at rest → held |
| --- | --- | ---: | ---: |
| SwiftUI light | ![SwiftUI light](../../swiftui/faces.png) | 466 | 9.78 → 8.74 |
| SwiftUI dark | ![SwiftUI dark](../../dark/faces.png) | 462 | 7.86 → 6.10 |
| Glassloom Mac light | ![Mac light](../../desktop/faces.png) | 472 | 19.95 → 14.76 |
| Windows dark, desktop | ![Windows desktop](desktop-faces.png) | 385 | 2.31 → 2.04 |
| Windows dark, touch layout | ![Windows touch layout](touch-faces.png) | 1,419 | 2.31 → 2.04 |

Contrast compares the strongest central stroke against the median interior color on either side of the glyph. It does not certify every letter pixel. SwiftUI's dark face changed from RGB (54, 53, 51) to (73, 72, 71). Windows changed from (169, 171, 172) to (180, 182, 183) below white ink. A brighter press would further reduce legibility.

## Why the desktop change covers 24 × 22 px

The [shared circular button](../../../../../../crates/glassloom/src/button.rs) painted white at opacity 34/255. Reconstructing that blend over the resting RGB values with a circular coverage mask predicts every held channel within one level. The predicted areas match both captures. The bright rim gains only four levels at the top and five at the bottom. The white question mark also hides some change. These values explain the smaller measured height without a clipped hit target. The desktop region falls 14.9% below the nominal disk, outside the 12% limit. The 44 × 42 px response falls within that limit.

## Motion and routing

| Capture | Press to 80% | Entry | Escape | Invoke | Peak on early Escape | Minimum on reopening during exit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SwiftUI dark | 17 ms | 125 ms | 75 ms | 133 ms | 100% | — |
| [First desktop](first/desktop.json) | 71 ms | 109 ms | 51 ms | 96 ms | 55.6% | 43.4% |
| [Desktop](desktop.json) | 56 ms | 117 ms | 116 ms | 109 ms | 0.9% | 45.6% |
| [First touch layout](first/touch.json) | 74 ms | 133 ms | 100 ms | 125 ms | 57.4% | 43.5% |
| [Touch layout](touch.json) | 37 ms | 116 ms | 109 ms | 99 ms | 57.3% | 49.8% |
| [Developer reduced motion](reduced.json) | 37 ms | 0 ms | 0 ms | 0 ms | 100% | — |

Times use the [Mac projection](../../../../../../scripts/verify-help-motion.py) over the sampled panel's observed endpoints. Entry, Escape and Invoke span 10–90% of the change. Desktop Escape showed one and two intermediate levels across runs. Both miss the minimum of three. The repeat desktop entry ended before 10% was visible. Both interruptions closed cleanly. Reactivation during exit kept the panel open and avoided stale dismissal. Done closed synchronously in Glassloom. SwiftUI's Done took 75 ms.

The [desktop](nested-desktop.json) and [touch layout](nested-touch.json) runs each covered 20 nested checkpoints. Holding Escape through a repeat dismissed only Session. A fresh Escape closed Calendar. Tab, Shift-Tab, Space and Invoke restored focus as in the [Mac Glassloom traces](../../../README.md#nested-calendar-and-session-help). SwiftUI left both panels open during held Escape. Physical touch, Narrator speech, high DPI, GPU presentation times and other guest themes remain unverified.

## Regrade or repeat

Run `python3 verify.py` here with Pillow and NumPy to check the [archived measurements](report.json) and report outstanding differences. Use `python3 verify.py --strict` to require all visual checks. It exits with failure for these captures.

Build with `scripts/build-windows-arm64 -o target/help.zip almanac`. Extract on a foreground Windows ARM64 test desktop using dark apps at 96 DPI. In a fresh Windows PowerShell process run `.\capture.ps1 -Executable .\almanac.exe -OutputDirectory .\run`. On a machine with this checkout run `python3 verify.py --compact run replay --strict` with a new destination.

The [driver](capture.ps1) reads the client rectangle at (336, 0) every four pixels over 352 × 320 px and keeps an 80 × 64 px crop of the button at (608, 0) at native resolution. Each row of a samples PNG contains one flattened RGB grid followed by the button crop. Timestamps include scheduling and screen copies. The first recording slept 3 ms between reads and wrote raw bytes. The repeat slept 1 ms and encoded differences against the prior frame. Neither interval determines the actual display rate.
