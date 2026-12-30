# Catching Dispatch while it moves on Windows

On Windows 11 ARM64 build 26300.10251 in UTM, the 704 × 512 client ran at 96 DPI with the Neptune driver. The [capture](capture.ps1) sent mouse events and Home, End and Escape to the foreground example. It sampled the grip at x = 352 and the backdrop at y = 10. The [recording](steps.json) identifies the stripped ARM64 executable by SHA-256. No desktop images were saved by this probe.

The three resting grip centers were 350, 176 and 70 px from the top. Opening reached 350 at 309 ms. End reached 70 at 174 ms and Home returned to 350 at 173 ms.

| Input during travel | Pointer down y | Held center y | Center after drag to y = 245 | Rest after release |
| --- | ---: | ---: | ---: | ---: |
| End, no drag | 160 | 149 | — | 70 |
| Opening, first pickup | 390 | 377 | 232 | 176 |
| Opening, second pickup | 374 | 363 | 234 | 176 |

The stationary press was closest to the middle stop when released. It resumed toward the previously requested upper stop. Both entry drags preserved the initial pointer offset while the backdrop finished dimming. Escape during entry reversed at y = 460 and restored the original backdrop by 400 ms.

**Timing limits.** Each retained row gives elapsed milliseconds, detected center (−1 if absent), backdrop red and the sample time that triggered a pickup or reversal (−1 until triggered). The clock restarts after sending the initiating input. A foreground pixel read precedes pointer down, so the grip may advance before the app handles it. An earlier exploratory run missed a fast-moving pickup. This replay checks a successful catch within the 28 px handle, including the relative drag distance. It cannot establish reliable acquisition at every speed. The sampler keeps changed readings and selected time checkpoints. These times include VM and screen-copy delays. Frame rate, native touch, other scales and perceptual agreement with SwiftUI remain unverified here.

## Repeat

On the build host, run `scripts/build-windows-arm64 -o target/dispatch-windows.zip dispatch` with the [Windows toolchain](../../../../../docs/integration.md). Extract it on an interactive test desktop. Run the capture in a fresh Windows PowerShell process using a new output directory. Keep Dispatch unobstructed.

```powershell
.\capture.ps1 -Executable .\dispatch.exe -OutputDirectory .\run
```

Run `python3 verify.py` here for the archived trace or `python3 verify.py run/steps.json` for a fresh capture. The [desktop verifier](../../../../../scripts/verify-dispatch-layout.py) independently checks the 68 settled actions and accessibility.
