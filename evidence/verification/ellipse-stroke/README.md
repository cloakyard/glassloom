# Windows ellipse borders at 96 DPI

The production ellipse passed both original overlap limits in the Windows 11 ARM guest. We kept the existing drawing path. The [live mask and moving backdrop study](../desktop-shape-masks/README.md) and [input replay](../shape-actions/README.md) cover the other shape checks.

| Background | SwiftUI overlap required | Earlier Windows capture | Current Windows ARM | Tighter curves on the same guest |
| --- | ---: | ---: | ---: | ---: |
| Light | 88.5769% | 88.7532% | [88.8933%](current/strokes/light.png) | [88.9021%](tighter/strokes/light.png) |
| Dark | 88.8928% | 88.8129% | [89.3728%](current/strokes/dark.png) | [89.2063%](tighter/strokes/dark.png) |

The [original comparison](../shapes/windows/shapes-dark/results.json) missed the dark ellipse target. The [current comparison](results.json) uses the same foreground rule, reference and scale allowance. The [SwiftUI study](../../../reference/interaction/ShapeReference.swift) ran on macOS 27.2.1 (26B131) in a key window at 2× with ordinary contrast, motion and transparency. Each 1× Windows pixel covers four reference samples. The target is one percentage point below the maximum binary overlap possible on that grid.

On December 30, 2026 the [Windows 11 ARM guest](current/host.json) ran build 26300.10251 in UTM with a VirtIO 3D adapter. The foreground client measured 520 × 352 px. The test drew the original 128 × 64 pt ellipse with a 4 pt inside stroke. SendKeys pressed C three times to change the upper board from light to dark, back to light and back to dark. UI Automation confirmed [one stable foreground window](current/strokes/states.json). All six borders passed in both colors. Both repeated frames matched the full original client exactly.

The [second build](test.json) applied the Windows path drawing tolerance of `0.01 / window.scale_factor()` to the ellipse stroke. The five neighboring tiles stayed identical. The light score rose by 0.0088 percentage points but the dark score fell by 0.1665. The dark overlap on this guest already passed with the production path. Differences between the historical Windows runner and the ARM guest cannot be attributed to a renderer optimization from these observations.

This replay controls the background of the six tiles. It leaves Windows appearance unchanged. The lower glass row, the compact gray rim, theme switching, fractional DPI and physical display timing are outside this comparison.

## Repeat

Build the Shapes example with Windows glass enabled. In a fresh output folder on a 96 DPI Windows desktop, run the [four-step plan](../../../ports/windows/shape-strokes.json) using PowerShell.

```powershell
.\ports\windows\search-panel.ps1 -Executable .\shapes.exe -Plan .\ports\windows\shape-strokes.json -OutputDirectory .\stroke-capture
```

From the repository root, run `python3 scripts/verify-ellipse-stroke.py --capture stroke-capture` against that folder. To check the archived comparisons, run the following commands.

```sh
study=evidence/verification/ellipse-stroke
python3 scripts/verify-ellipse-stroke.py --capture "$study/current" --check-recorded "$study/results.json"
python3 scripts/verify-ellipse-stroke.py --baseline "$study/current" --capture "$study/tighter" --check-recorded "$study/test.json"
python3 -m unittest scripts.test_ellipse_stroke
```
