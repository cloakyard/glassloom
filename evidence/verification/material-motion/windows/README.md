# Moving text on five Windows materials

**All 1,280 protected labels passed the 4.5∶1 contrast check.** The lowest contrast on moving glass was 4.6715∶1 for secondary text. The lowest overall was 4.5823∶1 on an opaque surface. These are per-pixel minima across the fully covered parts of the letters.

![Five Windows material thicknesses above the same surfaces without their labels](coffee.png)

| Appearance setting | Frames | Labels | Minimum primary | Minimum secondary |
| --- | ---: | ---: | ---: | ---: |
| Live glass | 80 | 800 | 4.9083∶1 | 4.6715∶1 |
| Increased contrast | 16 | 160 | 13.8896∶1 | 7.9321∶1 |
| Opaque | 16 | 160 | 7.3539∶1 | 4.5823∶1 |
| Both | 16 | 160 | 13.8896∶1 | 7.9321∶1 |

The [Windows appearance replay](../../material-preferences/windows/README.md) also checks automatic and pinned values while the operating system changes appearance.

## What the capture measures

On December 30, 2026, Windows 11 ARM64 build 26300 ran in UTM 5 on an M2 Max with macOS 27.3.1. GPUI reported the Red Hat VirtIO GPU 3D controller and driver 100.6.101.58000. The D3D11 window started at 96 DPI and simulated 2× rendering in a 1,600 × 320 client area. A script advanced the frames without touch, keyboard or pointer input.

The [shared desktop chart](../../../../crates/glassloom/examples/material_motion.rs) renders the same [scene](../../../../crates/glassloom/examples/material/motion.rs) as the [Metal study](../metal/README.md). Five thicknesses use `.protect_text(true)` with a 15 pt semibold title and 13 pt medium subtitle. A second row supplies the exact backgrounds without text. Four photographs and a moving black and white boundary run in light and dark appearances. The [collector](../../../../ports/windows/material_motion.py) waits for matching frame numbers on both rows and two matching client reads before advancing.

![Windows dark material over a moving black and white boundary](split.png)

The [two masks](masks.png) isolate 569 primary and 308 secondary pixels per plate. The [sample atlas](samples.png) contains all 561,280 such pixels and their matching backgrounds. The [capture record](capture.json) identifies the executable and raw pixel stream by SHA-256 and lists all 128 frame inputs. The [results](results.json) can be checked without a VM.

```sh
python3 scripts/verify-material-motion.py --windows
```

## Capture again

Use a prepared Windows checkout on the signed-in ARM64 desktop with a 96 DPI display and room for the chart. Install Pillow in the Python environment. Use a fresh capture directory and keep the window in front.

```powershell
cargo build --locked -p glassloom --features windows-glass --example material_motion
python ports/windows/material_motion.py target/debug/examples/material_motion.exe reference/groups target/windows-motion
```

This run used the [ARM64 cross-build](../../../../scripts/build-windows-arm64). Transfer the raw directory intact to the grading environment with NumPy and Pillow, then run the following.

```sh
python3 scripts/verify-material-motion.py --windows --pack target/windows-motion --folder target/windows-graded
python3 scripts/verify-material-motion.py --windows --folder target/windows-graded
```

The chart switches public material options directly. Live OS preference changes, antialiased glyph edges, blur transitions, stripe suppression and display timing need separate checks. The stepped capture cannot establish frame rate or physical GPU performance.
