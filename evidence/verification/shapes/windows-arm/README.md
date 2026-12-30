# Windows ARM default glass

**Partial.** On December 30, 2026, the Windows ARM app passed all 96 settled lens comparisons, but the compact dark gray rim still missed its SwiftUI target. The [light](shapes-light/results.json) and [dark](shapes-dark/results.json) reports retain the individual pixel scores and open differences.

The [fractional movement test](../fractional/README.md) adds 128 tagged changes in both appearances. The first matching frames agreed with independent settled reads. On the dark gray lens, all 16 half-point changes stayed closer to zero than to SwiftUI. The [reflection experiment](../coarse-rim/incident-light/fractional/README.md) made this movement less accurate.

## Setup and input

- Windows 11 ARM64 build 26300 ran in UTM at 96 DPI with the Red Hat VirtIO GPU 3D controller. The [app log](shapes-dark/app.log) records Neptune initialization. The Windows glass feature used a native ARM64 debug build of the shapes example, cross-compiled for aarch64-pc-windows-gnullvm. The stripped binary had SHA-256 `1f34db422342d28852184cdf2d5a86246ba3e3cff0ad9f89d81f9d5865f25d23`.
- The original 2× SwiftUI [light](../../../interaction/shapes/light/swiftui/conditions.json) and [dark](../../../interaction/shapes/dark/swiftui/conditions.json) windows on macOS 27.2.1 (26B131) used standard contrast, transparency and motion. The [native study](../../../../reference/interaction/ShapeReference.swift) provided the mask, settled backdrops and tap ownership.
- The [Windows replay](../../../../ports/windows/default_shape.py) sent mouse clicks, Tab, C and left or right arrow keys to foreground windows. The 80 frames comprise 38 standard, 12 clipped and 30 reversal frames. All 42 mouse positions agreed with SwiftUI. Windows UI Automation found focus on the window and no actionable children in all 68 sampled trees. The four Tab captures preserved the pixels.
- The [light](shapes-light/turns/inputs.json) and [dark](shapes-dark/turns/inputs.json) traces record the instants the input calls started. Gaps within the immediate burst ranged from 0.122 to 1.478 ms. The delayed sequence used 80.701 to 81.526 ms gaps. These times describe the scripted keys only. The screenshots check the settled result after each sequence. This does not measure input latency, frame pacing, wheel inertia or physical touch.

## Findings

Three compact 76 × 72 pt lenses used gray, plum to amber and teal to cream boundaries. Each appearance contributed 15 forward cycle comparisons and 33 changes from forward, reverse and burst input. The [motion test](../response/README.md) measured signed RGB changes within the native mask. Each change beat a frozen frame and was closer to the native change than to zero. All 28 settled arrow positions, including both clamped ends and each return, reproduced the corresponding clipped C-key image exactly. The ellipse stroke overlap passed both original 1× targets at 88.89% light and 89.37% dark.

| Compact gray lens | Continuous rim error | Circular comparison | Outer 1 pt share of absolute error |
| --- | ---: | ---: | ---: |
| Light | 9.379 | 11.045 | 84.15% |
| Dark | 5.044 | 4.422 | 80.81% |

For each appearance, the continuous rim must improve on the adjacent circular control against the **same SwiftUI reference**. The [grader](../../../../scripts/verify-default-windows.py) keeps the full 2 pt gate and splits it into two bands for diagnosis. In dark appearance the outer 836 native samples are 4.557 RGB levels too dark on average and the inner 880 are 1.048 levels too bright. Every continuous rim RGB sample matched both the [earlier Windows Server](../windows/shapes-dark/curves.png) and [1× X11](../../../interaction/shapes/linux/dark/x11-1/curves.png) captures in both appearances. Investigate shared edge coverage before adjusting platform-specific rendering. The virtual graphics result does not establish physical GPU performance or screen reader speech.

## Starting with dark apps

On December 30, 2026, we repeated the mouse and keyboard replay on Windows 11 ARM64 build 26300 in UTM at 96 DPI, starting with dark app appearance. The [recorder](../../../../ports/windows/default_shape.py) selected Light and Dark separately. The [appearance helper](../../../../ports/windows/appearance.py) restored and checked the original app setting after each pass.

All 80 PNGs matched the archived images byte for byte, including the clipped views and reversals. UI Automation observations agreed apart from window handles. The two result reports differed only in the intervals between scripted key presses. The immediate burst ranged from 0.157 to 0.590 ms and the delayed burst from 81.049 to 82.071 ms. All 96 settled comparisons passed again. The dark gray rim still measured 5.044 against the 4.422 circular comparison.

The [Windows touch replay](../scroll/windows/README.md) separately checks scrolling under Clear, Regular and Frosted shapes, including continued travel after release and another contact during motion. The key intervals above do not measure that motion.

## Recheck

From the repository root with Python, NumPy and Pillow installed, verify the archived frames and negative controls.

```sh
python3 scripts/verify-default-windows.py --check-recorded
python3 -m unittest scripts.test_default_windows scripts.test_default_motion scripts.test_shapes
```

Add `--require-targets` to the grader to fail on the known dark rim difference. To capture fresh results, sign in to a Windows test desktop at 100% scaling with Pillow, the desktop build prerequisites and local PowerShell scripts available. Start with either Light or Dark app appearance. Run Python with assertions enabled and keep the window unobstructed.

```powershell
cargo build --locked -p glassloom --features windows-glass --example shapes
python ports/windows/default_shape.py target/debug/examples/shapes.exe target/windows-default
python scripts/verify-default-windows.py --capture target/windows-default --require-targets
```
