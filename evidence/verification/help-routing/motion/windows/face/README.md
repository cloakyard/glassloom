# Windows Calendar Help over a bright toolbar

**The repaired controls passed every check on the repeat run.** Windows 11 ARM64 build 26300.10251 ran at 96 DPI in UTM 5 on an M2 Max on December 30, 2026. We kept dark apps enabled and used synthetic mouse, keyboard and UI Automation Invoke. Both captures used the [same ARM64 executable](paired/host.json) with the change from `cedc418fd`. The first desktop Escape after guest startup showed only two intermediate levels. That sampling gap remains open.

## Foreground and press feedback

[Almanac](../../../../../../crates/glassloom/examples/almanac/scene.rs) supplies the bright toolbar color through [GlassHelpLink::opaque_backdrop](../../../../../../crates/glassloom/src/button.rs). The shared foreground solver now tests both ink choices with the press overlay in place. The glyph and overlay use the same color. On the measured gray glass the question mark changed from white to black. Pressing now darkens the face, like [SwiftUI over light content](../../swiftui/faces.png). The app stays in dark appearance.

| Windows target | Hover, held and released | Changed bounds | Changed area | Approximate contrast at rest → held |
| --- | --- | ---: | ---: | ---: |
| 24 px desktop | ![Desktop after pairing](paired/desktop-faces.png) | 24 × 24 | 451 px | 9.11 → 6.89 |
| 44 px touch layout | ![Touch layout after pairing](paired/touch-faces.png) | 44 × 44 | 1,543 px | 9.11 → 6.89 |

Both runs showed the same areas. The interior changed from RGB (169, 171, 172) to (146, 148, 149), then returned to its resting color. No control changed size. The question mark, pressed bounds and overlay differ from [SwiftUI on a dark toolbar](../../dark/faces.png). This checks legibility and response across different backgrounds. The comparison does not establish identical materials.

## Input and timing after pairing

| Windows run | Press to 80% | Entry | Escape | Invoke | Early Escape peak | Minimum while reopening |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [First desktop](cold/desktop.json) | 57 ms | 75 ms | 48 ms | 125 ms | 52.8% | 45.5% |
| [Repeat desktop](paired/desktop.json) | 57 ms | 109 ms | 82 ms | 125 ms | 58.6% | 48.8% |
| [First touch layout](cold/touch.json) | 71 ms | 117 ms | 84 ms | 123 ms | 56.3% | 50.6% |
| [Repeat touch layout](paired/touch.json) | 59 ms | 100 ms | 92 ms | 108 ms | 56.2% | 48.5% |
| [Repeat reduced motion](paired/reduced.json) | 54 ms | 0 ms | 0 ms | 0 ms | 100% | — |

The [first desktop run](cold/report.json) captured only two intermediate Escape levels above 10% and below 90%. The [repeat](paired/report.json) recorded three on desktop and four in the touch layout. Both layouts opened once on release and restored focus on dismissal. Reopening during exit caused no stale dismissal. Done still closed synchronously. In each run [desktop](paired/nested-desktop.json) and [touch layout](paired/nested-touch.json) also passed 20 nested checkpoints apiece. Holding Escape through a repeat closed only Session. A fresh Escape closed Calendar.

The current controls use the same timing, area and event checks as the original Windows captures. The historical baseline expects a lighter held face with white ink. The paired check requires the opposite direction with black ink. Use the following commands here to check the repeat, reproduce the first-run gap and reproduce the original failures. Adding `--strict` to either of the last two commands returns failure.

```sh
python3 verify.py paired --strict
python3 verify.py cold
python3 verify.py
```

## Before the fix

In two earlier runs on Windows 11 ARM64 build 26300.10251, the 24 px and 44 px controls opened only on release. UI Automation exposed the correct bounds and focus. The white question mark lost contrast over the bright toolbar while the guest used dark apps. The smaller button also missed the press area and Escape sampling checks.

The December 30, 2026 runs used UTM 5 on an M2 Max, 96 DPI, synthetic mouse, keyboard and UI Automation Invoke. Both used [the same binary](host.json) from revision `778a3d680`. Each strip shows hover, held press and release. The [Mac references](../../README.md) used macOS 27.3.1, Xcode 27.3 and a 2× display. The backgrounds differ.

| Face | Rest, held, released | Changed pixels above 6 levels | Approximate contrast at rest → held |
| --- | --- | ---: | ---: |
| SwiftUI light | ![SwiftUI light](../../swiftui/faces.png) | 466 | 9.78 → 8.74 |
| SwiftUI dark | ![SwiftUI dark](../../dark/faces.png) | 462 | 7.86 → 6.10 |
| Glassloom Mac light | ![Mac light](../../desktop/faces.png) | 472 | 19.95 → 14.76 |
| Windows dark, desktop | ![Windows desktop](desktop-faces.png) | 385 | 2.31 → 2.04 |
| Windows dark, touch layout | ![Windows touch layout](touch-faces.png) | 1,419 | 2.31 → 2.04 |

Contrast compares the strongest central stroke against the median interior color on either side of the glyph. It does not certify every letter pixel. SwiftUI's dark face changed from RGB (54, 53, 51) to (73, 72, 71). Windows changed from (169, 171, 172) to (180, 182, 183) below white ink. A brighter press would further reduce legibility.

### Why the desktop change covers 24 × 22 px

The [shared circular button](../../../../../../crates/glassloom/src/button.rs) painted white at opacity 34/255. Reconstructing that blend over the resting RGB values with a circular coverage mask predicts every held channel within one level. The predicted areas match both captures. The bright rim gains only four levels at the top and five at the bottom. The white question mark also hides some change. These values explain the smaller measured height without a clipped hit target. The desktop region falls 14.9% below the nominal disk, outside the 12% limit. The 44 × 42 px response falls within that limit.

### Earlier motion and routing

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

Install Pillow and NumPy for the Python checks. The [original measurements](report.json) remain available alongside the [paired results](paired/report.json).

Build with `scripts/build-windows-arm64 -o target/help.zip almanac`. Extract on a foreground Windows ARM64 test desktop using dark apps at 96 DPI. In a fresh Windows PowerShell process run `.\capture.ps1 -Executable .\almanac.exe -OutputDirectory .\run`. On a machine with this checkout run `python3 verify.py --compact run replay --strict` with a new destination.

The [driver](capture.ps1) reads the client rectangle at (336, 0) every four pixels over 352 × 320 px and keeps an 80 × 64 px crop of the button at (608, 0) at native resolution. Each row of a samples PNG contains one flattened RGB grid followed by the button crop. Timestamps include scheduling and screen copies. The first recording slept 3 ms between reads and wrote raw bytes. The repeat slept 1 ms and encoded differences against the prior frame. Neither interval determines the actual display rate.
