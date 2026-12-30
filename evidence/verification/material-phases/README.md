# Moving stripes under SwiftUI Material

**Keep the shipping filter.** On this chart the [deeper filter](../material-deep/README.md) cut mean error in the change between adjacent frames from 1.509 to 0.779 sRGB levels. It also increased that error on **127 individual steps** and moved dark Ultra Thick farther from SwiftUI in color on **all 1,392** of its samples. The earlier whole-cycle variation test missed these failures.

| Mean absolute error over 7,120 samples | Shipping | Trial | Closer | Tied | Farther |
| --- | ---: | ---: | ---: | ---: | ---: |
| RGB at a given phase | 13.696 | 10.612 | 5,504 | 0 | 1,616 |
| Departure from the cycle mean | 8.389 | 3.435 | 6,920 | 64 | 136 |
| Signed change to the next phase | 1.509 | 0.779 | 6,898 | 95 | 127 |

The worst step occurred on dark Ultra Thin at 1× with 16 pt bars moving from phase 11 to 12. Error rose from 2.727 to 3.037 levels. Check this phase when adjusting the shared blur. For color, inspect dark Ultra Thick at 2× with 13 pt bars at phase 16. Error rose from 7.025 to 13.240. The trial changed both filtering and tint, so this comparison cannot isolate which caused the difference.

The four widths held out of the earlier filter fit (22, 24, 25 and 26 pt) all improved on signed change and departure from the cycle mean across 1,940 samples. Color was worse on 394 of those samples. The [results](results.json) also compare the six individual 8 pt bar centers from the [stationary study](../material-bars/README.md) at each phase. On light Ultra Thin at 2× the largest single step among these centers was 0.141 levels on SwiftUI, 6.000 on shipping WebGPU and 1.771 in the trial.

## What was measured

The [SwiftUI chart](../../../reference/interaction/MaterialReference.swift) ran in a key foreground window on macOS 27.3.1 (26C91), Apple M2 Max, Xcode 27.3, at 2× on December 30, 2026. Both Aqua appearances used standard contrast with Reduce Transparency off. The fixture shifted only the striped artwork left by one point at a time, waiting at least 120 ms before each ScreenCaptureKit still. Across 771 captures it covered widths 3–26 pt in dark appearance and 8 pt in light. Both appearances repeated the 8 pt cycle in reverse. Each corresponding cell matched exactly. The first and last cells of every cycle matched too.

Playwright drove Chromium 161 on Metal WebGPU at 1× and 2×. The [new recording](capture.json) includes both appearances at 8 pt and both filters. Every dark 8 pt cell matched the [older hardware sweep](../material-deep/capture.json), which supplies the other 23 dark widths. The packages had different planner hashes. The shader, material module and measured read footprints matched for each filter. The verifier independently checks the old per-pixel variation before measuring the new errors.

One sample is a thickness, scale, appearance, bar width and phase. At each of the five plate centers we average 64 vertical cells, each 1 × 16 pt, starting at x = 536 pt. Each cell preserves three channels in sRGB code values. For the motion metrics, subtract the cycle mean or take the signed change first, then compare to SwiftUI and average the absolute errors across positions and channels. This preserves direction and removes constant color offsets. Each cycle includes its closing step exactly once. Wider bars contribute more phases. The two appearances contribute different numbers of samples.

The eight original static chart states were pixel-identical in fresh runs of the old and new fixtures. The light and dark normal frames matched phase zero. Absolute colors differed from the older archived SwiftUI chart by about five levels on the stripe patch, so use the moving reference for these comparisons. The older bar grader independently matched all 6,120 center measurements from the 204 fresh 8 pt captures. These settled steps do not measure frame pacing, continuous touch, other light widths, photography, iOS, iPadOS or other renderers.

## Reproduce

With NumPy and Pillow installed, run from the repository root. Omit `--csv` for a comparison against the stored report only. The CSV contains a row for each of the 7,120 samples. Its step starts at the indicated phase.

```sh
python3 scripts/test_material_phases.py
python3 evidence/verification/material-phases/verify.py --csv "$(mktemp -d)/phases.csv"
```

For a new capture, build the site and install its Playwright Chromium first. Use a 2× Mac with ScreenCaptureKit access and keep the chart active. The script expects an Apple GPU and compares the archived dark cells exactly.

```sh
out=$(mktemp -d)
mkdir -p "$out/raw/swiftui"
xcrun swiftc reference/interaction/ControlRecording.swift reference/interaction/MaterialReference.swift \
  -target arm64-apple-macosx26.0 -o "$out/reference"
"$out/reference" "$out/raw/swiftui" --phases
node ports/web/build.mjs "$out/web"
node evidence/verification/material-bounded/capture.mjs "$out/web" "$out/raw/web" --deep --reference-phases
python3 evidence/verification/material-phases/verify.py --pack "$out/raw" --folder "$out/packed"
```

The compact 16-bit PNG tables use three rows per phase, one per RGB channel. Each row stores the full exposed stripe line at physical resolution followed by 320 exact cell sums. Reverse captures are indexed by phase for direct comparisons. The [grader](verify.py) checks registration, returns, material order, source conditions, archive integrity and per-phase results.
