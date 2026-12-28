# Validate the packaged Web app in Edge

Sign in to the **Windows desktop** and run Windows PowerShell 5.1 from that session. Edge runs headlessly but still needs the signed-in user's graphics session. For a scheduled run, select “Run only when user is logged on”. The script rejects service session 0.

Copy this directory to a writable folder. Obtain the [Glassloom Web ZIP](../../web/README.md) and the full expected SHA-256 from the build that produced it. Use the inner `Glassloom-Web-dev-<hash>.zip` if the workflow artifact has an outer archive. The ZIP must contain `glassloom-web/index.html` and one versioned module directory.

From this directory in PowerShell, run the following commands. Supply the path to the ZIP and the expected 64 hexadecimal digits at the prompts.

```powershell
$zip = Read-Host 'Path to the Glassloom Web ZIP'
$sha = Read-Host 'Expected ZIP SHA-256'
powershell.exe -NoProfile -NonInteractive -File .\Run-Glassloom.ps1 -Package $zip -ExpectedSha256 $sha
$LASTEXITCODE
```

To request a separate SwiftShader comparison, repeat the command with `-Software`. Check the recorded renderer and GPU string to see which backend Edge actually chose.

The harness verifies a private copy of the ZIP, starts a loopback-only server and opens Edge with a temporary profile. It needs no downloads. It exercises the light and dark fader, keyboard adjustment from 50% to 51%, automatic text contrast, a background reversal, Route selection and a two-step Search for “Bay”. Enter must open Sunset Bay and preserve Route.

Each run creates a `results-*` directory beside the script. Inspect `result.json` for the Windows build, Edge version, module, package digest, backend and interaction results. A completed run also saves seven PNGs including both reversed backgrounds. Route and return captures wait for the selection face to land within half a CSS pixel of the Route target. A failed Search step can include `searchFailure` flags for focus, hit testing and input delivery.

| Exit code | Meaning |
| --- | --- |
| 0 | Interactions passed with a visible WebGPU or WebGL 2 canvas. |
| 1 | Setup or a check failed. Inspect the recorded stage. |
| 2 | Interactions completed with an opaque fallback on at least one check. |

This is a 390 × 720 CSS pixel browser check with emulated color schemes and mouse and keyboard input. It records label colors for review. Native Windows controls, physical touch, contrast ratios and display timing remain unverified.
