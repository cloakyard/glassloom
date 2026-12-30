# Calendar Help on Windows ARM64

See the [paired foreground comparison](face/README.md) for 24 and 44 px button presses, the dark SwiftUI reference, cold and warm Escape samples and nested focus.

On Windows 11 build 26300.10251 in UTM at 96 DPI, [Almanac](../../../../../crates/glassloom/examples/almanac/scene.rs) opened Help from a mouse click and from Space. Escape and a click outside returned the sampled column to its original values. A second Escape during entry reversed before reaching the open state. The [filtered event log](events.json) shows one dismissal for each opening.

| Action | Intermediate column readings | 10–90% change | First reading at rest |
| --- | ---: | ---: | ---: |
| Click Help | 8 | 125 ms | 231 ms |
| Escape | 5 | 100 ms | 176 ms |
| Space | 7 | 93 ms | 223 ms |
| Click outside | 5 | 71 ms | 141 ms |

The [sampler](capture.ps1) read one column of the foreground 688 × 484 client at x = 570. Each [row](steps.json) contains elapsed milliseconds, red at y = 75 and summed red over y = 60…273. It retained changes and a final sample. The input clock restarted after sending the event. The table uses the first readings crossing 10% and 90% of the change between the observed endpoints. In the interruption trial, the driver requested Escape on the first poll at or after 85 ms. The column turned at 165 ms and returned to its closed sum at 276 ms.

These samples include VM scheduling and screen-copy time. The [Mac comparison](../README.md) measures the popover region and the button separately. The Windows column excludes the Help button. Its pressed appearance, touch, reduced motion, other scales and parity with SwiftUI timing remain unverified here.

## Repeat

Run `scripts/build-windows-arm64 -o target/almanac-windows.zip almanac` in a [prepared checkout](../../../../../docs/integration.md). The stripped binary in this capture had SHA-256 `65af049c2662e0048eb364a81a71609cda8c1ca5d7a038eb88f731bb07013a27`. Extract the archive on an interactive Windows test desktop and use a fresh PowerShell process. Keep Almanac in the foreground.

```powershell
.\capture.ps1 -Executable .\almanac.exe -OutputDirectory .\run
```

Run `python3 verify.py` in this directory for the archived samples or `python3 verify.py run` to check a fresh capture including its application log.
