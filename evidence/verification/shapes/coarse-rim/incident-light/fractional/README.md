# Moving the lens under a fixed light

**Keep the [incident-light trial](../README.md) deferred.** It lowered the average error in settled images for every dark lens. The change between poses became less accurate for the gray lens at all three distances. Neither colored lens beat a frozen image across quarter-point steps.

On December 30, 2026, Playwright moved the production Web default glass layer in Chromium 161.0.8219.4 on macOS 27.3.1 (26C91), with 1× WebGPU through SwiftShader. The comparison uses the [native captures](../../../fractional/capture.json) of 2× SwiftUI on that OS and 1× Windows 11 ARM64 build 26300 in UTM. All inputs were scripted. The Windows capture ran the shipping renderer. The experimental edits ran only in the browser. Across all 33 poses, both appearances and all three middle-row crops, the Web baseline stayed within one RGB level of Windows in every channel.

## Signed RGB changes

Each 76 × 72 pt lens moved from 0 to +2 to −2 to 0 pt in quarter-point increments over fixed split colors. Each diagonal step moved both axes by the listed amount. We compare successive RGB differences on the SwiftUI 2× grid. Relative RMS error divides the residual by the size of the reference change. Lower is better, with 1.0 equivalent to predicting zero change throughout. At ¼ pt SwiftUI repeated 16 of 32 transitions, while Glassloom moved throughout. The pooled result includes those stationary phases, so it measures agreement with settled pixel positions and cannot establish perceived smoothness or latency.

| Dark lens | Mean absolute RGB error, baseline → trial | ¼ pt relative error | ½ pt relative error | 1 pt relative error |
| --- | ---: | ---: | ---: | ---: |
| Gray, horizontal | 2.809 → 2.777 | 0.9822 → 0.9882 | 0.8867 → 0.8981 | 0.7923 → 0.8052 |
| Plum and amber, vertical | 2.514 → 2.492 | 1.0333 → 1.0324 | 0.9181 → 0.9188 | 0.7753 → 0.7779 |
| Teal and cream, diagonal | 2.728 → 2.685 | 1.0224 → 1.0111 | 0.8828 → 0.8729 | 0.7315 → 0.7233 |

Separate dark runs isolate the two edits. With only the reflection change, quarter-point error rose to 0.9889 for gray, stayed at 1.0333 for plum and fell to 1.0105 for teal. With only the shadow change, the mean settled error fell across all three lenses, but diagonal motion worsened at every distance. Color and direction vary together in this chart. A follow-up would need to move each backdrop in all three directions to separate their effects.

## Regrade or repeat

The [results](results.json) list gain and relative RMS error in pairs for ¼, ½ and 1 pt. The six PNGs store signed differences from Windows with 128 added per channel, one row of three lens crops per distinct pose in first-appearance order. The [verifier](verify.py) reconstructs them losslessly and checks the trajectory and scores against the same SwiftUI reference. The full and baseline light frames matched exactly. All 198 browser frames repeated byte for byte.

Run from the repository root with Python, NumPy and Pillow. A fresh capture also requires Node, patch and the site's Playwright Chromium. Use new output directories. The [capture script](capture.py) patches temporary copies of the chart and WGSL. The [manifest](capture.json) identifies the exact module and shader revisions.

```sh
study=evidence/verification/shapes/coarse-rim/incident-light/fractional
python3 "$study/verify.py"

out=target/fractional-incident
mkdir -p "$out"
export GLASSLOOM_WEB_PACKAGE="$out/web"
node ports/web/build.mjs "$GLASSLOOM_WEB_PACKAGE"
python3 "$study/capture.py" "$out/raw"
python3 "$study/verify.py" --pack "$out/raw" --folder "$out/packed"
diff "$study/results.json" "$out/packed/results.json"
```
