# Resizing horizontal bars on Windows

Windows 11 ARM64 build 26300 in UTM ran the same [scroll bars example](../../../../crates/glassloom/examples/scroll_bars/scene.rs) as [Ubuntu](../linux/README.md). The guest reported a Red Hat VirtIO GPU 3D controller. [Renderer output](light/renderer.txt) confirms creation of a Neptune device. The [test process](runtime.json) ran in the interactive console session with a temporary Python 3.13.12 installation and Pillow 13.0.0. It sent keyboard and mouse input to the foreground window.

Both [Light](light/observations.json) and [Dark](dark/observations.json) kept one 720 × 400 client area at 96 DPI throughout the [23 steps](../../../../ports/safe_area.steps). The [grader](../../../../scripts/verify-safe-area-bars.py) measured 44,448 pixels across two swatch scanlines per horizontal state. Every color was within three levels per channel. All 88 button centers were within 1 px. The wider **Details** button followed the leading edge into right-to-left layout.

| Left edge of item 16 | Before resizing | Leading grows 32 px and trailing grows 24 px | Center again with both bars wide |
| --- | ---: | ---: | ---: |
| Left to right | 300 px | [332 px](light/expanded.png) | 304 px |
| Right to left | 300 px | [324 px](dark/rtl-expanded.png) | 296 px |

The displacement on expansion matched the [SwiftUI reference](../README.md) in both directions. When the bars shrank, item 47 remained at the far end. Clicking **Top** restored the leading item in [both](light/top.png) [directions](dark/rtl-top.png). The eager stack kept its right anchor on resize.

The bare edge treatment exposes underlying labels through the buttons. These measurements cover settled positions and input. They do not grade material appearance, text contrast, motion timing, fractional scaling, touch, UI Automation or speech.

## Reproduce

Recheck the saved frames with Python, Pillow and NumPy.

```sh
python3 scripts/verify-safe-area-bars.py windows
```

For a fresh ARM64 executable on a configured cross-build host, run `scripts/build-windows-arm64 -o target/bars-arm64.zip scroll_bars`. The recorded executable had SHA-256 `aa0cb4d4a2ff50872c98ed690f51b6ab3155cec749fb4ae5affbd583881db92d`.

Extract the executable to `target` in a Windows checkout. Start with Light apps at 100% scaling in an unlocked test desktop. The recorder temporarily switches apps to Dark for the second run and restores the prior setting.

```powershell
python -m pip install -r ports/windows/requirements.txt
python scripts/record-scroll-bars-windows.py target/scroll_bars.exe target/safe-area --safe-area
python scripts/verify-safe-area-bars.py windows target/safe-area
```
