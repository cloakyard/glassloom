# Standard materials at both contrast levels

The [SwiftUI fixture](../../../reference/interaction/MaterialReference.swift) and the [Glassloom chart](../../../crates/glassloom/examples/material/scene.rs) put five 608 × 80 pt surfaces over navy, cream, green, coral and alternating eight-point bars. Each row contains a primary and a secondary foreground swatch. The test exchanges the first two colors, exchanges the next two and reverses the bars. This checks sensitivity to position and neighboring colors using the same four colors.

## Reference and inputs

- SwiftUI on macOS 27.3.1 (26C91), 2×, Xcode 27.3. The key window used Aqua and Dark Aqua, with Reduce Transparency and Increase Contrast off. The fixture requested increased contrast locally with SwiftUI’s underscored environment key and recorded the observed public `colorSchemeContrast`. The key appears only in the reference tool. [Sixteen steps](swiftui/states.json) cover both contrast levels and appearances. The original PNG hashes precede ICC conversion to sRGB.
- Metal on Apple M2 Max, same OS and scale. A [hidden window](../../../reference/interaction/MaterialReplay.rs) replayed scripted keys in both appearances. Four [before frames](before/) preserve the previous live defaults. The [light](mac/light/states.json) and [dark](mac/dark/states.json) traces record 42 states after calibration.
- Windows 11 ARM in UTM, build 26300.10251, 96 DPI. The [42-step replay](windows/states.json) uses keyboard input through SendKeys.
- Ubuntu 26.10 ARM in UTM with Mesa software Vulkan and X11 under Xvfb at 1×. The [42-step replay](ubuntu/states.json) uses xdotool keyboard input.
- The [Web replay](../../../site/scripts/test-material-package.mjs) imports `glassloom-e8241688b221d687` from the extracted 495,156-byte Web preview. The ZIP SHA-256 is `12a2d66269160106cea56c2fe5299c3adc303cc0cfc130923bfdcf0ea777602e`. Playwright reuses the site's material chart, clicks controls and emulates media preferences. Chromium 161.0.8219.4 with SwiftShader captured 58 states each for WebGPU and WebGL 2 at 1× and 2×. Firefox 162.0.1 and WebKit 27.2 captured 24 states each with both GPU APIs disabled. One route requests contrast through the public `increaseContrast` callback while the canvas stays visible. Another uses `prefers-contrast` and lets the chart bypass the canvas.
- The [earlier reduced-transparency reference](../../interaction/material/README.md) remains the independent target for the regular solid treatment.

## How to read the measurements

See the [complete report](results.json). Face error is mean absolute sRGB channel difference on the 0–255 scale across four patches per thickness. The original arrangement informed the fit. The swapped arrangement was held out. All five thicknesses must improve independently in both arrangements. The second measure averages the colors of two four-point horizontal strips per surface in one-point columns. These strips span the four colors, transitions and stripe field without crossing the labels.

| Metal vs. SwiftUI | Face error before | Face error after | Strip error before | Strip error after |
| --- | ---: | ---: | ---: | ---: |
| Light | 21.55 | 6.23 | 24.49 | 8.93 |
| Light, swapped | 26.67 | 8.02 | 25.00 | 9.69 |
| Dark | 28.18 | 6.97 | 26.54 | 9.93 |
| Dark, swapped | 23.13 | 9.15 | 25.59 | 10.18 |

The report lists peak-to-peak stripe contrast, strip chroma error (channel range), primary and secondary ink errors, and the effect of independently changing blur, tint, brightness and saturation. The explicit solid request and increased contrast also run together on desktop. In increased contrast the sampled backgrounds stop changing when the backdrop swaps. The lowest foreground-to-face ratios are 8.36 in light and 7.93 in dark. Every capture step references a PNG. Identical frames share one file within a trace.

The 10–90% edge width uses the same two strips. Average their sRGB channel values with weights 0.2126, 0.7152 and 0.0722. Normalize to the local averages at x=40–55 and x=230–245, then interpolate the two threshold crossings across the navy/cream boundary. This is a chart-specific transition width. The light Regular result on the original bands narrowed from 12.45 to 10.75 pt on Metal. SwiftUI measured 118.48 pt. Face color and stripe errors improved while this broad transition moved farther from the reference.

The original peak-to-peak test includes the broad transition from coral to gray. To isolate visible stripes, fit a quadratic trend and the two phases of a 16 pt sinusoid over four complete periods at x=536–599. `barSignal` is twice the fitted amplitude averaged across RGB. The light Ultra thin signal fell from 59.43 to 30.03 levels on Metal. SwiftUI measured 0.23 levels. The new presets reduce average stripe error, but thin surfaces still show the bars and some thicker rows retain more detail than before.

The comparison covers static surfaces. Live foreground vibrancy still differs, particularly on light secondary ink. Exact swatches do not establish glyph, edge or motion parity. Real operating-system preference transitions and live rendering in Firefox and WebKit remain outside the study.

## Repeat the checks

From the repository root with NumPy and Pillow installed, regrade the stored pixels and exercise negative cases.

```sh
python3 scripts/verify-material.py
python3 scripts/verify-material-contrast.py
python3 scripts/test_material_contrast.py
```

To repeat the SwiftUI reference with a 2× Mac display, screen capture access and both accessibility preferences off, run the following in a graphical session. The reference becomes the foreground window. The Metal replay uses the prepared Glassloom build environment.

```sh
mkdir -p target/material-reference
xcrun swiftc reference/interaction/ControlRecording.swift reference/interaction/MaterialReference.swift \
  -target arm64-apple-macosx26.0 -o target/material-chart
target/material-chart "$PWD/target/material-reference" --contrast
python3 scripts/verify-material-contrast.py --capture-mac target/material-metal
python3 scripts/verify-material-contrast.py --check mac target/material-metal
python3 scripts/verify-material-contrast.py --plan target/material-plan.json
```

The generated plan targets the Material example in the desktop replay harnesses. Pass the folder containing `host.json` and `material/` to `--check windows` or `--check ubuntu`. To check a fresh Web package, serve a production build of the site, install the site’s Playwright browsers and use an empty output directory.

```sh
SITE_URL=http://127.0.0.1:4321 node site/scripts/test-material-package.mjs \
  target/unpacked/glassloom-web target/material-web
python3 scripts/verify-material-contrast.py --check web target/material-web
```
