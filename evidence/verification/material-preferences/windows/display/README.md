# Windows contrast and transparency

Glassloom now follows the Windows contrast theme in an open window and at startup. On this Windows 11 ARM64 guest the system chose a dark gray background (32, 32, 32) with white text. All five material thicknesses used that pair for both text roles. The same result held when the app pinned Light or Dark, protected small text or forced its own opaque high-contrast treatment.

| Previous build in the contrast theme | Updated build in the same theme |
| --- | --- |
| ![Five translucent plates that ignored the system contrast request](light.png) | ![The five opaque plates use Windows background and text colors](contrast-light.png) |

## What changed

The [Windows renderer](../../../../../patches/gpui-0.2.2-windows-display-preferences.patch) reads display preferences when the window opens, when settings or colors change and when it becomes active again. The shared window supplies those values to controls. It checks Windows preferences outside the frame loop. [Standard materials](../../../../../crates/glassloom/src/material.rs) use the system color pair in a contrast theme. With overlapped content disabled on its own, they keep the usual opaque Light or Dark palette. The [Windows high contrast parameter](https://learn.microsoft.com/en-us/windows/win32/winauto/high-contrast-parameter) describes both settings.

| Scenario | Result on the updated build |
| --- | --- |
| Standard contrast, pinned appearances | [Light](light.png) and [Dark](dark.png) matched the previous build |
| Overlapped content disabled | The original window on reactivation and a new window matched [opaque Light](solid-light.png). Switching to Dark matched [opaque Dark](solid-dark.png). |
| App increases contrast with overlapped content disabled | The [explicit treatment](disabled-override.png) took priority until the system contrast theme was enabled |
| Windows contrast theme enabled | Six captures, including a fresh window, produced identical opaque backgrounds, swatches and text |
| Return from each setting | The initial live chart returned byte for byte. The test recorded the original system settings and colors again. |

The [previous build](before.json) ignored both preferences. An [intermediate build](notification.json) responded to the contrast theme and started correctly with overlapped content disabled. A session-only edit to overlapped content left the open window unchanged. The [final replay](record.json) checks reactivation after opening a second window. On return to ordinary transparency the driver explicitly sends WM_SETTINGCHANGE to the test window. It does not rely on the temporary edit broadcasting that message. If a setting changes silently while the app stays active, the next activation or notification is still required.

## Verification

The 19 captures include 17 states of one 640 × 480 client and two fresh windows. The offline check verifies 95 plates, including backdrop witnesses, both ink swatches and fully covered letter pixels on each solid face. [All 41 appearance captures](repeat.json) on the final executable matched the [prior Windows replay](../README.md) byte for byte.

The host was an Apple M2 Max running macOS 27.3.1. The test used Windows 11 ARM64 build 26300.10251 in UTM at 96 DPI with VirtIO 3D, D3D11 and injected keyboard input. These checks cover standard materials and settled client images. Other Windows contrast palettes, individual control colors, the Windows Transparency effects toggle, screen reader speech and presentation latency need separate checks.

## Repeat

Run `python3 evidence/verification/material-preferences/windows/display/verify.py` with Pillow to check the archived captures without changing settings.

For a new capture, build `scripts/build-windows-arm64 -o target/display.zip material` on the [Mac host](../../../../../ports/windows/arm64.md). Copy the extracted binary to a Windows checkout. On an unlocked, dedicated 96 DPI test desktop with Python and Pillow, start with ordinary contrast and overlapped content enabled. The [driver](../../../../../ports/windows/material_display.py) changes those settings for the interactive session, restores them in a finally block and checks the returned values. Leave the desktop free and let the driver finish.

```powershell
python ports/windows/material_display.py .\material.exe target/display --change-test-session
python evidence/verification/material-preferences/windows/display/verify.py --capture target/display
```
