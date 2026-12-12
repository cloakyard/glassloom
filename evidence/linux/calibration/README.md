# Shared calibration checks

On December 12, 2026 the Linux checkout ran on Debian 13 with Mesa 25.0.7 llvmpipe, LLVM 19.1.7 and software Vulkan. The examples were built on the host from the locked Linux manifest. The captures ran in a separate offline runtime container with Xvfb and Openbox or headless Sway.

## Built-in defaults

The [16 pairs](default-pairs.json) compare the same 2× X11 windows from `bc2fefd3` and the shared resolver in `985a60f6`. Each entry gives the size and SHA-256 shared by the two decoded RGB frames. Every channel matched. In both light and dark appearances the cases were the library, toolbar, button, slider and switch at rest, plus the button, slider and switch held down. The held frames differed from their corresponding resting frames.

## Live editing

[Workbench at 2×](workbench.png) shows the built-in Regular profile. Raising frost scale to 1.75 changed both the live specimen and the controls while leaving the reference crop identical. Compare and Reset restored the original specimen and control pixels. Reload restored the edited pixels. The reference uses the stored capture’s RGB bytes. Display color management and font rendering can differ between hosts.

## Saved profile

The [test profile](profile.calibration) uses a frost scale of 0.99 to exercise a non-default value in the probe. The built-in scale stays at 1. This run tested profile propagation and the existing thresholds. It does not establish that 0.99 is a better fit.

The Linux capture script recorded [96 light frames](light.json) and [104 dark frames](dark.json). Each window log contained the test profile. The verifier checked matching X11 and Wayland pixels at 1× and 2×, including activation changes, clipping, overlap and resize. It separately graded the capsule interior and outer 2 pt rim against the stored SwiftUI fixtures. The first cold X11 attempt recorded an empty black chart. The capture script now waits for visible chart detail outside the specimen. These reports come from a complete rerun with the same comparison limits.

To reproduce with the standard Docker build, run from the checkout root.

```sh
./scripts/compare-linux --calibration evidence/linux/calibration/profile.calibration
GLASS_APPEARANCE=dark ./scripts/compare-linux --calibration evidence/linux/calibration/profile.calibration
```

The reports cover Linux software rendering. Hardware, native Metal and D3D11, motion timing and accessibility require separate checks.

## Reflection and color

The December 12 follow-up used `738b7415` with the same Linux renderer and software adapter. [The edited workbench](finish.png) shows the [four-setting example](finish.calibration) in dark mode. The exaggerated profile makes each adjustment visible. The built-in defaults stay at 1.

For each independent edit, the 2× X11 workbench loaded a partial v1 file with just that setting. The table counts pixels with any changed RGB channel relative to the default Regular frame. The reference rectangle was identical in every case. Coordinates in points start at x = 24 and y = 107, 309 and 511. Each region is 500 points wide. The reference and live regions are 150 points high and the controls region is 84 points high.

| Setting | Light live | Light controls | Dark live | Dark controls |
| --- | ---: | ---: | ---: | ---: |
| `rim.width.scale=1.75` | 32,991 | 10,547 | 31,124 | 10,505 |
| `highlight.scale=0` | 2,496 | 1,124 | 2,486 | 1,103 |
| `halo.scale=0` | 18,054 | 9,289 | 17,045 | 9,350 |
| `saturation=0` | 69,599 | 12,074 | 69,575 | 12,068 |
| All four example settings | 69,557 | 12,056 | 69,482 | 12,003 |

Pressing **B** after loading the example restored the original live and control pixels. Pressing **B** again restored the edited pixels. The 16 default frames from the previous build (`fb606a77`) and this build matched the [recorded hashes](default-pairs.json), including the held controls.

The first replay of the prior [frost profile](profile.calibration) had three gray frames during 1× Wayland focus changes in light mode. The GTK focus window could cover the specimen. The capture helper now starts it floating at the corner and prevents resizing. The full rerun reproduced all 96 light and 104 dark frames, including the three inactive frames. Both verification reports matched the original JSON, including all RGB hashes.

The offscreen WGSL and generated HLSL checks ran on llvmpipe through OpenGL. The HLSL check used glslang 15.2.0 to compile SPIR-V. At 1× and 2× both passed the response checks for Clear, Regular, Frosted, a button, a group, a continuous corner, a lifted thumb and an inactive lens. The Linux specialized thumb matched the general shader within one channel level. With Increase Contrast set in the shader, the four edits left pixels unchanged. The worst interior or rim mean absolute error against the archived high-contrast Metal tonal steps was 0.32/255 in light and 0.50/255 in dark.

```sh
python3 scripts/windows-shader.py --check
python3 scripts/check_wgsl.py
python3 scripts/check_wgsl.py evidence/macos/dark
python3 scripts/check_wgsl.py --hlsl
python3 scripts/check_wgsl.py --hlsl evidence/macos/dark
```
