# Reconnecting a scanner during a press

Hold Scan Document in the Windows tray menu. Disconnect and restore Scanner without lifting or moving the pointer. The original press must no longer import an image, and a fresh press at the same point must still work.

| Step | [Before](before.json) | [After](current.json) |
| --- | --- | --- |
| Mouse down | Scan Document focused | Scan Document focused |
| Offline | Still enabled and focused | Disabled, menu focused |
| Scanner restored | Still focused | Enabled, menu focused |
| First release | One import, menu dismissed | Zero imports, open menu highlights the row under the pointer |
| Fresh press and release | Menu already closed | One import, Capture button focused |

Both runs end with one import. The `changes` value counts action log entries at each UI Automation checkpoint, so the verifier catches an import on the wrong release. The `picker` value counts visible Scanner controls. Each command reports its enabled and keyboard focus flags.

## Which binaries ran

The [original UI Automation tree](ui-automation.txt) comes from stock Lightbox at `d3538a180`, executable SHA-256 `40b58bd213dc525311c159c800e7d39465f49c1a159179af1c5138cad96494bf`. The first ten elements precede the tray click. Only the menu and its three rows are accessible afterwards. UI Automation could not switch the underlying device picker while this modal menu was open.

The held-press runs use `d3538a180` and `32faebf4a` with the same [test-only source bindings](source.patch). F7 and F8 call the example’s existing device handler. The patch leaves the menu, tray adapter, mouse input and command callbacks intact. Each JSON includes the test executable digest. The [stock five-click replay](../README.md) also passed again after the fix with no bindings, executable SHA-256 `c5a5a7eef103b2b37c961b754e910e2f80a88c20c75670e8a1d8bd787dccde15`. The action and UI Automation files matched the preceding stock run byte for byte.

Windows 11 ARM64 build 26300.10251, 96 DPI, UTM 5, December 30, 2026. The [driver](../../../../ports/windows/status-reconnect.ps1) used injected mouse and keyboard input. The scanner and imports use sample data. Physical device hotplug remains untested.

## Repeat

Use a disposable checkout with the [Windows prerequisites](../README.md#repeat). In that checkout apply the fixture to the example only and build it. The archived runs used the ARM64 cross-builder with Rust 1.101.0 and LLVM-MinGW 20261215. Extract the ZIP into the Windows example directory.

```sh
git apply evidence/verification/status-windows/reconnect/source.patch
scripts/build-windows-arm64 -o target/reconnect.zip lightbox
```

Run the driver from the current checkout in Windows, with the modified example and a fresh output directory. Keep both Windows driver scripts together. The captured run inlined the same reconnect branch into the main driver.

```powershell
.\ports\windows\status-windows.ps1 -Examples .\target\examples -OutputDirectory .\target\reconnect -Reconnect
python evidence/verification/status-windows/motion/verify.py --reconnect target/reconnect
```

Run `python3 evidence/verification/status-windows/motion/verify.py` to check both archived runs and the [motion comparison](../motion/README.md).
