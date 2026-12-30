# Live Windows appearance changes

All five material thicknesses followed the Windows app theme in the same window. When the app pinned Dark, all five stayed dark through the same Light → Dark → Light cycle. The 41 client captures include startup and eight states in each of five configurations. The 50 automatic and 50 pinned plate comparisons matched the explicit reference images exactly.

| Configuration | Light | Dark |
| --- | --- | --- |
| Default | [Regular](regular-light.png) | [Regular](regular-dark.png) |
| Shifted backdrop and protected text | [Protected](protected-light.png) | [Protected](protected-dark.png) |
| Same, with increased contrast | [Contrast](contrast-light.png) | [Contrast](contrast-dark.png) |
| Opaque, protected text | [Solid](solid-light.png) | [Solid](solid-dark.png) |
| Opaque, protected text and increased contrast | [Both](solid-contrast-light.png) | [Both](solid-contrast-dark.png) |

The [Windows display replay](display/README.md) tests a system contrast theme and disabled overlapped content separately. All 41 appearance captures above also matched on that build.

## Repeat the test

Use an unlocked Windows 11 ARM64 test desktop at 96 DPI with Python and Pillow. Leave the foreground free. Build the [material example](../../../../crates/glassloom/examples/material.rs) and run the driver from the repository root.

```powershell
cargo build -p glassloom --example material
python ports/windows/material_appearance.py target/debug/examples/material.exe target/appearance
python evidence/verification/material-preferences/windows/verify.py --capture target/appearance
```

The [driver](../../../../ports/windows/material_appearance.py) temporarily changes the current user's AppsUseLightTheme preference and broadcasts ImmersiveColorSet. It restores the previous preference on exit. In the chart, A switches between the live window appearance and a pinned value. D toggles the visible appearance and pins it. The test changes contrast and opacity through the example controls. It does not switch Windows contrast themes.

The recorded run used Windows 11 ARM64 build 26300.10251 in UTM with the VirtIO 3D adapter. [The recording](record.json) retains the example binary hash, window observations, ordered render states and SHA-256 of each PNG. Ten distinct PNGs suffice because repeated states were identical. To check them offline, run `python3 evidence/verification/material-preferences/windows/verify.py` with NumPy and Pillow. Use `--pack` with a verified capture to refresh the archive.

The verifier checks the window identity, state sequence, backdrop colors, plate interiors and both ink swatches. It compares each full image with its explicit Light or Dark reference. This measures settled appearance. It does not establish notification latency, physical display timing, or agreement with SwiftUI blur widths. For text contrast during motion, see [the moving backdrop measurements](../../material-motion/windows/README.md).
