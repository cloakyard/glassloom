# Conditional groups on Windows 11 ARM

On December 28, 2026 we tested the [same three checkboxes](../../../../crates/glassloom/examples/group_probe.rs) as on Linux. The guest was Windows 11 Pro build 26300, ARM64, UTM with Neptune WDDM2, light appearance at 96 DPI. The [driver](../../../../ports/windows/group_probe.py) sent keys to the foreground GPUI window. The window client measured 360 × 200 px.

All 19 stops passed. The 48 UI Automation checkbox entries matched the [SwiftUI order, values and offsets](../swiftui.jsonl). Tab and Shift-Tab wrapped across the outside sibling, including while it was alone. Reinstating the other boxes restored their values and their position ahead of the focused sibling. Space fired exactly one callback for each of the three controls.

The check reads the corresponding client PNG at every stop. Each checkbox occupied 16 × 16 px. The focused one alone had a 3 px ring. At 96 DPI Windows rendered 13 bright pixels inside the checkmark, fewer than the Linux renderer. The Windows check uses a separate ink range and the same bounds, ring and background checks. No transition was requested. This tests settled changes and focus, leaving high DPI, Narrator speech and presentation timing open.

Build with `python3 scripts/build-windows-arm64 --output group.zip group_probe`. Extract the executable into a fresh folder in the guest, then run the following from the checkout in an interactive Windows session with Python and Pillow.

```powershell
python ports/windows/group_probe.py path/to/group_probe.exe run
```

Regrade with `python3 scripts/verify-group-windows.py run` or omit the directory to verify this recording.
