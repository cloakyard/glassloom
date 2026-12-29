# Small text on standard materials

Use [small-text protection](../../../docs/integration.md#choose-a-standard-material) when the backdrop can wash out a label. On the [dark Ultra Thin chart](mac/dark/normal.png), primary and secondary ink measured **4.17∶1 and 3.68∶1** on Metal. [With protection](mac/dark/protected.png), the same samples measured **8.38∶1 and 7.09∶1**. All five rows respond to a backdrop swap. Turning the option off restored the original pixels.

The tradeoff is a brighter light face and a darker dark face. On the original background arrangement the mean absolute face error against the [SwiftUI chart](../material-contrast/README.md) rose from 6.60 to 20.95 levels out of 255 across 14 live comparisons. The [default finish](../material-finish/README.md) remains available and unchanged. Real preference changes, moving edges, glyph antialiasing, residual stripes and the transition width difference from SwiftUI still need work.

## What passed

On December 30, 2026, we measured two solid ink rectangles and the face between them on each of five thicknesses. The table gives the lowest ratio for each role across the [recorded comparisons](results.json). Each test uses the unrounded ratio. The two arrangements put the samples over cream and navy respectively. Coral, green and stripes cover other parts of the materials.

| Treatment | Primary | Secondary |
| --- | ---: | ---: |
| Protected live, original colors | 7.73∶1 | 5.02∶1 |
| Protected live, swapped colors | 6.61∶1 | 4.88∶1 |
| Protected solid | 7.35∶1 | 4.58∶1 |
| Increased contrast | 13.89∶1 | 7.93∶1 |

The [Rust](../../../crates/glassloom/src/material.rs) and [Web](../../../ports/web/material.mjs) implementations limit each fully covered channel after applying the developer's profile. They scale the backdrop weight and tint contribution together, accounting for saturation before clamping. This requires no GPU readback or additional blur samples. The [uniform tests](../../../site/scripts/test-profiles.mjs) sweep reachable 8-bit values with a two-level allowance on rounded ink. This is a model of the supplied sRGB colors. Custom text, partial coverage, stacked content and alternate compositing require separate checks.

When the surface is solid, only secondary text on light Regular, Thick and Ultra Thick changes. Increased contrast takes priority. The [test chart](../../../site/src/pages/showcase/materials.astro) allows changing protection without a GPU. The Web layer reads the flag during fallback without invoking the live profile callback.

## Replays

The 154 recorded states include repeated frames. The scripts keep one copy of each identical frame in its capture folder. The original 406-state finish check also passed on the updated renderers.

- [Mac](mac/host.txt) ran 22 scripted key states in a hidden 2× Metal window on an Apple M2 Max with macOS 27.3.1 (26C91).
- [Windows 11 ARM](windows/host.json) ran 22 SendKeys states under D3D11 at 96 DPI in UTM.
- [Ubuntu 26.10 ARM](ubuntu/host.json) ran 22 xdotool states at 1× under Xvfb with software Vulkan in UTM.
- [Chromium 161](web/chromium-webgpu-1/host.json) ran 18 states per configuration with software WebGPU and WebGL 2 at 1× and 2×. [Firefox 162](web/firefox-opaque-1/host.json) and [WebKit 27.2](web/webkit-opaque-1/host.json) each ran eight states with both GPU APIs disabled. Playwright drove the chart on the same Mac using the [extracted preview](../../performance/control-usage/README.md#web). The Web checks include baseline frames from the ordinary replay. These counts overlap and should be reported separately.

## Repeat

Run the first three commands to regrade the archive and check the host calculations. The Mac capture uses the [prepared build environment](../../../docs/integration.md). Use fresh output directories.

```sh
python3 scripts/verify-material-text.py
python3 scripts/test_material_contrast.py
node site/scripts/test-profiles.mjs
python3 scripts/verify-material-text.py --capture-mac target/material-text-mac
python3 scripts/verify-material-text.py --check mac target/material-text-mac
python3 scripts/verify-material-text.py --plan target/material-text-plan.json
```

Use the plan in the desktop replay harness with the Material example. Pass the parent of the resulting material folder to `--check windows` or `--check ubuntu`. For Web, follow the [package capture steps](../material-contrast/README.md#repeat-the-checks), then run `python3 scripts/verify-material-text.py --check web target/material-web`.
