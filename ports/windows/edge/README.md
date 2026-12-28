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

## Check touch at four browser scales

Use the same ZIP and checksum in a separate pass. Run one Edge session at a time.

```powershell
powershell.exe -NoProfile -NonInteractive -File .\Run-Glassloom.ps1 -Package $zip -ExpectedSha256 $sha -Touch
$LASTEXITCODE
```

Repeat with `-Touch -Software` for SwiftShader. This pass uses the DevTools Protocol to send touch contacts to the 390 × 720 CSS pixel viewport. It leaves desktop display settings unchanged. Edge emulates standard motion at 1× and 1.25×, then reduced motion at 1.5× and 2×. These four combinations check both motion paths. They cannot isolate an effect of scale from an effect of motion preference.

Each pass records 52 states in `result.json` and eight captures of the tab bar. The test checks the following behavior at every scale.

- On the dark fader, enabling automatic contrast sets all five labels to white. Reversing the background changes the sampled artwork and sets the labels to black.
- A 230 ms hold retains Regular. Dragging beyond both stops previews Frosted and Clear. Cancel restores Regular without a change event. A new drag commits Frosted exactly once.
- Holding Guide for 240 ms and dragging to Saved moves the face while Guide stays selected. Cancel returns the face to Guide. A second drag passes Saved and reverses to Route. Lifting selects Route. The raised face grows on each axis under standard motion. Reduced motion keeps the tab dimensions. Each settled center must land within half a CSS pixel of its target.

To check an archived run on a machine with Python 3.9 or newer and Pillow, pass the folder containing `result.json` and all eight PNGs to the following script from the repository root.

```sh
python3 ports/windows/edge/verify-touch.py path/to/results-directory
```

The checker also compares the Route and Saved regions in the preview and release captures. Each must change by more than one RGB level on average. This detects a stale image pair. It does not grade optical fidelity, contrast ratios, physical touch, Windows DPI transitions or display latency.
