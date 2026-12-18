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

## Slider motion playback

The [workbench](../../../docs/integration.md#replay-slider-motion) at `401c33ac` ran at 2× on X11 with the software adapter above. It replayed the [Mac recordings](../../interaction/slider/motion) from macOS 27.2.1. Each appearance has 455 SwiftUI presentations. Metal has 500 light and 508 dark presentations. The workbench pairs pointer commands, interpolates time between drag commands and preserves elapsed milliseconds during a hold up to the next command. The first two rows display actual recorded frames. The live row draws a fresh thumb from the SwiftUI command history.

In the 930 × 658 pt client, press **M** and click the timeline at (230, 522) pt in light mode or (220, 522) pt in dark mode. The light sample lands at 1,868 ms during Fast drag. Load [the example profile](motion/edited.calibration) with **L** while paused. The table gives frame numbers from 1 and the [measured width and center](motion/results.json) in points. Centers are relative to the middle of the crop.

| Capture | SwiftUI frame | Width / center | Metal frame | Width / center | Live width / center |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Light](motion/light.png) | 158 | 28.5 / −43.75 | 204 | 29 / −40 | 28 / −60 |
| [Light edited](motion/edited.png) | 158 | 28.5 / −43.75 | 204 | 29 / −40 | 37 / −60 |
| [Dark](motion/dark.png) | 147 | 27.5 / +15.25 | 196 | 27 / +20 | 27 / 0 |

The verifier finds the three 400 × 80 px crops and requires an exact RGB match for both recordings. It measures the span on row 32, 4 pt above the track center. A pixel counts when any channel differs from the median of the first 16 pixels by more than 15 levels. This cut can be narrower than the box in the live readout.

The edit changed 2,892 live pixels and zero recorded pixels. Pressing **B** twice recovered the default and edited crops in turn. Stepping forward and back restored the same image. Two paused captures 700 ms apart were identical. The dark sample advanced to SwiftUI frame 148 while Metal stayed at 196.

For context, the [original macOS study](../../interaction/slider/motion/results.json) measured mean absolute width error across nine phases of 0.373 pt in light mode and 0.404 pt in dark mode. Center errors were larger. For Fast drag, Outward and Reversal, respectively, they were 1.894, 3.500 and 2.047 pt in light mode and 3.136, 7.050 and 2.979 pt in dark mode. These values compare the two Mac recordings. The live row uses simulated input and omits OS delivery and presentation delay. This check demonstrates profile changes at a fixed instant. It leaves hardware timing and new defaults open.

```sh
cargo test --locked --manifest-path ports/linux/Cargo.toml --example calibration
python3 scripts/verify-calibration-motion.py --check-recorded
python3 scripts/verify-slider-motion.py evidence/interaction/slider/motion --check-recorded
```

## Switch motion playback

The [switch workbench](../../../docs/integration.md#replay-switch-motion) at `88d55bfe` ran at 2× on X11 with the same Linux software renderer. The [Mac recordings](../../interaction/switch/interruptions) cover 2,591 standard and 2,543 reduced presentations across both apps and appearances. A 16-bit index maps each presentation to a lossless 160 × 104 px crop. The timeline preserves repeated presentations. The live backdrop uses the Metal crop’s upper-left color.

The interactive switch and the workbench share the transition state and paint code. [Twelve pairs of full-window RGB hashes](switch/default-pairs.json) matched between `ac3c49e4` and `6cc6084c`. In light and dark mode, the real switch rested on the left, lifted, traveled right, reversed left, stayed off on release and then committed on an early release to the right. The settled centers were −9 pt and +9 pt. This comparison covers the captured states on software Vulkan. It leaves timing on physical GPUs open.

### Compare a turn

Press **W** and click (172, 530) pt within a 930 × 658 pt client. The light recording lands at 1,778 ms, about 49 ms into the 150 ms turn. Press **T** to keep the time since the turn in the other motion mode. **Reduced** uses the Mac white thumb with horizontal travel. Each live sample applies the input commands at their recorded SwiftUI times without simulating display latency.

The [measurements](switch/results.json) give frame numbers from 1 and distances in points. The standard rows measure the darkest flanks across four central pixel rows. The reduced rows measure the white core on the midline. The verifier requires both recorded crops to match the original pixels.

| Capture | SwiftUI frame | Metal frame | SwiftUI span / center | Metal span / center | Live span / center |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Light](switch/light.png) | 135 | 198 | 52 / +4.25 | 51 / +5.25 | 52.5 / +3 |
| [Light edited](switch/edited.png) | 135 | 198 | 52 / +4.25 | 51 / +5.25 | 56 / +2.75 |
| [Light reduced](switch/reduced.png) | 110 | 193 | 31.5 / +4.25 | 31.5 / +4.25 | 32 / +2.5 |
| [Dark](switch/dark.png) | 136 | 190 | 52 / +4.25 | 51 / +5.25 | 52 / +2.75 |
| [Dark reduced](switch/dark-reduced.png) | 109 | 195 | 31.5 / +3.75 | 31.5 / +4.75 | 32 / +2.5 |

Loading [the exaggerated profile](switch/edited.calibration) changed 5,642 live pixels and zero pixels in either recording. The drawn box grew from 52.9 × 31.5 to 57.5 × 33.5 pt. Its center stayed at +2.91 pt. The darkest edge pixels shifted the measured center by a quarter point. Compare restored the default pixels, and the edit left the reduced white thumb unchanged. A forward, backward and forward step returned to the identical window. Paused captures 700 ms apart matched.

For the full trajectories, the [archived Mac study](../../interaction/switch/interruptions/results.json) reproduced the following mean absolute center errors in points over the first 400 ms after each turn. These compare the recorded Metal and SwiftUI windows.

| Appearance | Motion | 90 ms | 150 ms | 230 ms |
| --- | --- | ---: | ---: | ---: |
| Light | Standard | 0.823 | 0.591 | 1.189 |
| Light | Reduced | 0.232 | 0.232 | 0.439 |
| Dark | Standard | 0.421 | 0.628 | 0.811 |
| Dark | Reduced | 0.530 | 0.360 | 0.317 |

### Measure the held lens

Click (90, 530) pt in Standard mode to pause during the first lift. The [finish profile](switch/finish.calibration) increases rim width to 1.5× and highlight intensity to 1.6× while keeping the 52 × 32 pt box. The [switch masks](../../../scripts/switch_recording.py) divide the 2 pt band on each side of the nominal edge into arcs and flanks. The remaining inner pixels form the interior. Values below are mean absolute RGB errors against SwiftUI in channel levels out of 255.

| Appearance | Sample | Upper and lower arcs | Flanks | Interior |
| --- | --- | ---: | ---: | ---: |
| Light | Recorded Metal | 12.252 | 10.584 | 6.251 |
| Light | [Linux default](switch/light-held.png) | 12.527 | 10.622 | 6.338 |
| Light | [Linux edited](switch/light-finish.png) | 18.614 | 15.478 | 6.484 |
| Dark | Recorded Metal | 13.326 | 12.344 | 6.529 |
| Dark | [Linux default](switch/dark-held.png) | 12.658 | 12.571 | 6.647 |
| Dark | [Linux edited](switch/dark-finish.png) | 20.107 | 16.092 | 8.828 |

The edit increased all three errors in both appearances. The defaults remain unchanged. This flat backdrop cannot resolve line displacement. A striped reference and hardware runs are still needed.

```sh
python3 scripts/verify-calibration-motion.py --capture evidence/linux/calibration/switch/light-held.png --study switch --held
python3 scripts/verify-calibration-motion.py --check-recorded
python3 scripts/test_calibration_motion.py
```

## Group refraction

The [workbench](../../../docs/integration.md#measure-group-refraction) at `6d486848` uses the production toolbar with two 44 pt circles, an 8 pt gap and 32 pt joining spacing. The exposed blue and orange stripes match the stored Mac display RGB values, (55, 83, 136) and (230, 162, 68). The samples use a key window, Regular glass, 2× scale and standard accessibility settings. These comparisons use captured RGB bytes. They do not establish a color match across calibrated displays.

### What moves

The [first Mac run](../../interaction/refraction/scroll) and [repeat](../../interaction/refraction/scroll-repeat) each move the backdrop 64 pt forward and back in 1 pt steps. The [verifier](../../../scripts/verify-calibration-stripes.py) matches actual presentations by the exposed stripe above the glass. It grades each 32 pt period independently. The first dark Metal run skipped command 2. Its first period remains unscored. Both directions of the repeat have all 128 commands in each appearance. Across all complete periods the mean displacement error for recorded Metal against SwiftUI was 0.238–0.239 pt in light and 0.225 pt in dark.

For the first forward period in the light repeat, SwiftUI shifted the stripe 17.452 pt at the leftmost sample, 0.25 pt inside the glass. Metal shifted it 18.108 pt. Both exceed half a stripe period. The [shared phase calculation](../../../scripts/stripe_metrics.py) measures the first harmonic of red minus blue over 16 positions, every 2 pt. It compares the centerline with the bare row at the same column and unwraps the phase from the interior toward the edge. The [report](stripes/results.json) gives all 20 depths on each side in points. Positive displacement is inward.

The seventeenth position checks the return and completes the last change. The verifier checks the stripe order, exposed colors, white symbols and contrast. It allows up to 1.5 / 255 mean RGB difference from the initial tile on return because grid cells occupy different pixel positions. The face excludes the center 6 pt around each icon and the outer 2 pt. The rim covers the outer arcs from 2 pt inside to 1 pt outside. Color is mean absolute RGB error over the 16 distinct positions. Change is the mean absolute difference between corresponding signed RGB changes across 16 transitions. Neither score measures frame cadence.

### Linux measurements

The 930 × 658 pt X11 sweeps and same-size Wayland repeats had identical RGB pixels across all 17 tiles for each of four profiles in each appearance. The table compares those samples with the first forward period of the SwiftUI repeat. Color and change errors are in channel levels out of 255.

| Appearance and group scale | Mean bend error (pt) | Max bend error (pt) | Face color | Face change | Rim color | Rim change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Light 1](stripes/light.png) | 0.243 | 1.020 | 5.940 | 4.565 | 8.221 | 4.834 |
| [Light 0.97](stripes/light-0.97.png) | 0.181 | 0.934 | 5.949 | 4.577 | 7.856 | 3.937 |
| [Dark 1](stripes/dark.png) | 0.209 | 1.076 | 4.982 | 2.583 | 7.848 | 4.512 |
| [Dark 0.97](stripes/dark-0.97.png) | 0.153 | 1.101 | 4.987 | 2.594 | 7.416 | 3.478 |

The [0.97 profile](stripes/reduced.calibration) was selected after trying 0.95, 0.97, 0.98, 0.99, 1.01 and 1.02. It lowered mean bend and rim errors in both appearances. Face errors increased slightly and the worst dark displacement increased. The [zero profile](stripes/zero.calibration) left less than 0.5 pt apparent displacement at every depth. With [saturation alone at 0.7](stripes/saturation.calibration), face error increased to 12.184 in light and 10.777 in dark while mean bend error stayed within 0.001 pt of the defaults.

At 940 × 682 pt on Wayland, mean displacement error changed from [0.226](stripes/light-resized.png) to [0.163 pt](stripes/light-resized-0.97.png) in light and from [0.214](stripes/dark-resized.png) to [0.162 pt](stripes/dark-resized-0.97.png) in dark. Returning to the original window size restored the default grid exactly in both appearances.

### Fixed-position playback

In X11 at 930 × 658 pt, the workbench paused at every even step from 0 through 32. **B** switched between the edited and default profile at each position. Each lossless WebP strip stores 17 sets of three 320 × 128 px crops in SwiftUI, Metal and live order. Both reference lanes matched the Mac frames byte for byte in all 68 captures. The final live tile exactly matched the first tile in each sequence.

| Profile | Mean bend error (pt) | Max bend error (pt) | Face color | Face change | Rim color | Rim change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Light 1](stripes/light-fixed.webp) | 0.245 | 0.962 | 5.969 | 2.790 | 8.234 | 4.122 |
| [Light 0.97](stripes/light-fixed-0.97.webp) | 0.176 | 1.054 | 5.973 | 2.797 | 7.863 | 3.212 |
| [Dark 1](stripes/dark-fixed.webp) | 0.216 | 1.057 | 4.971 | 2.287 | 7.851 | 4.399 |
| [Dark 0.97](stripes/dark-fixed-0.97.webp) | 0.168 | 1.064 | 4.976 | 2.300 | 7.411 | 3.356 |

At a fixed position the worst error with the edited profile is 0.75 pt inside the edge in both appearances. Keep the default at 1. The sweep is helpful for quick comparisons. Use the fixed position for small differences, particularly for face changes between samples.

### Three-button checks

The offscreen check reads the exposed row of the [horizontal](../../interaction/refraction/texture) and [vertical](../../interaction/refraction/texture-vertical) SwiftUI fixtures and repeats it across each input. It draws all four layouts in the [original order](../../../scripts/toolbar_metrics.py) at a fixed position. Displacement uses the 16 pt stripes only. Face and outer arc measurements also cover the 10 and 20 pt stripe widths with unequal gaps and the eight-color sequence. Their masks are the ones used in the original texture study. Compare like fixtures across profiles.

WGSL and HLSL via glslang and SPIR-V gave the same rounded results on llvmpipe with OpenGL. The table shows default → 0.97. Each mean covers both sides of all four trios. Averages hide regressions. For example, the vertical 60, 36, 52 pt trio in light mode went from 0.299 to 0.313 pt. Rim color and rim change errors decreased across all patterns while face change errors increased.

| Appearance and reports | Axis | Mean bend error (pt) | Max bend error (pt) |
| --- | --- | ---: | ---: |
| Light [WGSL](stripes/stripes-wgsl-light.json) · [HLSL](stripes/stripes-hlsl-light.json) | Horizontal | 0.290 → 0.260 | 2.123 → 2.147 |
| Light | Vertical | 0.294 → 0.275 | 2.375 → 2.408 |
| Dark [WGSL](stripes/stripes-wgsl-dark.json) · [HLSL](stripes/stripes-hlsl-dark.json) | Horizontal | 0.251 → 0.242 | 2.032 → 2.066 |
| Dark | Vertical | 0.247 → 0.237 | 1.993 → 2.003 |

### Reproduce the comparisons

The [workbench guide](../../../docs/integration.md#measure-group-refraction) explains how to capture a sweep and the first playback period. The optional `--save-tiles` flag retains the three measured rows from each paused capture. The first command below checks the archived pair studies with Pillow and NumPy. For the last two commands, use the WebGPU measurement environment and repeat with `evidence/macos/dark`. The offscreen command takes a multiplier from 0 to 2 and emits a JSON report. It compares that value with 1 using the default finish.

```sh
python3 scripts/verify-calibration-stripes.py --check-recorded
python3 scripts/verify-calibration-stripes.py --capture target/sweep.png --appearance light
python3 scripts/verify-calibration-stripes.py --playback target/positions --save-tiles target/positions.webp
python3 scripts/check_wgsl.py evidence/macos --group-refraction-scale 0.97
python3 scripts/check_wgsl.py evidence/macos --hlsl --group-refraction-scale 0.97
```

These checks cover software rendering and archived Mac presentations. Repeat the edited profiles on native Metal, D3D11 and physical GPUs. A new default also needs checks on real content and changing gaps.

## Group edge control

The [development profile](group-edge/tuned.calibration) keeps the group scale at 1 and sets `group.edge.falloff` and `group.edge.filter` to 1. Both default to zero. Run the [workbench](../../../docs/integration.md#measure-group-refraction) at 2× with standard contrast, motion and transparency. These measurements use the renderer from `7de589d2` on Debian 13 with Mesa 25.0.7 llvmpipe. The active Linux window uses Vulkan on X11. SwiftUI and Metal use the [archived Mac repeat](../../interaction/refraction/scroll-repeat).

### Why use a 1 pt step

At 0.75 pt inside the left light edge, the default live image differs from SwiftUI by −0.908 pt when sampling positions 0, 2, …, 30. Starting one point later gives +0.395 pt. The sharp color transition can pass between samples. The new check measures the first harmonic at all 32 positions and keeps these two shorter sequences as independent diagnostics. It unwraps the phase from the interior and measures displacement inward on both sides.

Each lossless strip stores the SwiftUI, recorded Metal and live crops in that order for each step from 0 through 32. Pressing **B** toggled the profile at each position. The [verifier](../../../scripts/verify-calibration-stripes.py) checks both reference lanes against the original presentations. The 34 default frames shared with the earlier 2 pt studies matched in all three lanes byte for byte. At step 32 each live strip returned to its initial pixels. This is a comparison of paused positions. It does not measure input or display latency.

| Appearance and live profile | Outer 2 pt mean error | Outer 2 pt max error | Even mean | Odd mean | Full 10 pt mean | Full 10 pt max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Light default](group-edge/light.webp) | 0.228 | 0.426 | 0.655 | 0.381 | 0.169 | 0.514 |
| [Light tuned](group-edge/light-tuned.webp) | 0.120 | 0.239 | 0.257 | 0.098 | 0.104 | 0.274 |
| [Dark default](group-edge/dark.webp) | 0.335 | 0.483 | 0.647 | 0.483 | 0.190 | 0.483 |
| [Dark tuned](group-edge/dark-tuned.webp) | 0.154 | 0.344 | 0.183 | 0.223 | 0.116 | 0.344 |

All displacement errors are absolute distances in points. Even and odd means cover only the outer 2 pt. The [complete report](group-edge/results.json) includes signed differences by side and depth. The light left edge at 1.75 pt improved from +0.426 to −0.015 pt. At 0.25 pt it worsened from +0.109 to +0.228 pt. The dark left edge at 0.75 pt changed very little, from −0.322 to −0.321 pt. Keep the original defaults while reviewing these differences on other renderers.

| Window | Face color | Face change | Rim color | Rim change |
| --- | ---: | ---: | ---: | ---: |
| Light | 5.955 → 5.924 | 1.903 → 1.843 | 8.209 → 7.824 | 2.879 → 2.467 |
| Dark | 4.987 → 4.956 | 1.891 → 1.835 | 7.835 → 7.176 | 3.113 → 2.483 |

Color and change use the [same masks](#what-moves) and channel levels out of 255, now across 32 positions and 32 one-point transitions. Compare profiles within the same sampling interval.

### What the controls do

The [Metal patch](../../../patches/gpui-0.2.2-glass-group-edge.patch) and [WGSL](../../../shaders/glass.wgsl) use empirical coefficients fitted on the horizontal 16 pt pattern. The [generated HLSL](../../../ports/windows/renderer/glass.hlsl) comes from WGSL.

- Falloff keeps the smallest circle as the reference radius. Within the outer 8% of the original bend depth, mixed circles borrow up to 20% of the difference between the largest and smallest radii, capped at a 16% boost. The ray shortens by up to 4% slightly farther in. Its reach stays bounded by the configured bend. Group coverage, the joining contour and the hit areas stay fixed.
- Filtering increases the footprint of the existing detail sample near the edge. At 2× it blends toward mip level 2.25, fading from 0.3 to 2 pt inside. The number of texture samples stays fixed. The broader taps and the reflection parameters stay unchanged.
- The [shared paint request](../../../patches/glass.rs) carries both controls as normalized bytes. The desktop quad keeps its 64-byte glass prefix and 224-byte total size. The portable shader uses two previously reserved floats in the 112-byte uniform. The render paths use the same quantized values. Offscreen checks exercise each control separately, single surfaces and controls, inactive and increased-contrast groups, zero refraction, Clear and Frosted at 1× and 2×.

### Checks on other layouts and content

The following offscreen comparisons used llvmpipe with OpenGL. WGSL and HLSL through SPIR-V agreed to three decimal places. The horizontal and vertical trios use the earlier 2 pt spacing. Their means span the 10 pt profiles of all four layouts. The other stripe widths and eight-color sequence contribute only to color and change scores. All four of those scores improved for each pattern and axis.

| Appearance and reports | Axis | Mean displacement error (pt) | Max displacement error (pt) |
| --- | --- | ---: | ---: |
| Light [WGSL](group-edge/edge-wgsl-light.json) · [HLSL](group-edge/edge-hlsl-light.json) | Horizontal | 0.290 → 0.185 | 2.123 → 0.964 |
| Light | Vertical | 0.294 → 0.188 | 2.375 → 1.126 |
| Dark [WGSL](group-edge/edge-wgsl-dark.json) · [HLSL](group-edge/edge-hlsl-dark.json) | Horizontal | 0.251 → 0.140 | 2.032 → 0.902 |
| Dark | Vertical | 0.247 → 0.138 | 1.993 → 0.852 |

For the [coffee photograph](../../../reference/groups/coffee.png) and [text](../../../reference/groups/page-light.png), the verifier compares a two-button toolbar at five positions between 0 and 64 pt with [SwiftUI](../../interaction/content). It converts the reference to sRGB. Keep those scores separate from the display RGB stripe measurements. Rim errors fell from 9.755 to 9.516 in light and 9.218 to 8.950 in dark over the photograph. On text they fell from 8.663 to 8.151 in light and 8.774 to 7.103 in dark.

To reproduce, save 33 sequential 2× client screenshots per profile, named `00.png` to `32.png`. Pass `--save-tiles target/positions.webp` to keep the crops. Use `--appearance dark` and `evidence/macos/dark` for the dark runs.

```sh
python3 scripts/verify-calibration-stripes.py --playback target/positions --every-point
python3 scripts/verify-calibration-stripes.py --check-recorded
python3 scripts/check_wgsl.py evidence/macos --group-edge 1 1
python3 scripts/check_wgsl.py evidence/macos --hlsl --group-edge 1 1
```

### Renderer checks

The [first](group-edge/regions/first/summary.json) and [repeat](group-edge/regions/repeat/summary.json) Vulkan runs enabled both blends on the grouped cases in the [snapshot probe](../../../ports/linux/examples/backdrop_regions.rs). Each matched all 192 full and bounded comparisons and 144 more standalone and mixed comparisons. The copied area fell by 48.0% to 94.36% across four window sizes. At 1920 × 1080, serialized offscreen medians for full, bounded and direct draws were 24.09, 13.96 and 6.58 ms in the first run and 13.41, 8.79 and 5.29 ms in the repeat. These software measurements vary with host load.

The [Windows job](https://github.com/cloakyard/glassloom/actions/runs/48950214172) passed the native build, recording playback and D3D11 WARP readbacks. WARP checked each edge channel independently. It did not repeat the 2× study. A new default still needs native Metal, D3D11 and physical GPU measurements, including changing gaps and overlapping groups on moving artwork.

### Separate slider timing check

The standalone 2× [two-CPU test](../../../scripts/verify-slider-load.py) missed its timing limits on three runs of 64 drags across X11 and Wayland. Each run had three first samples more than 1 pt from the requested center. The first two matched all 36 held and released image pairs across the direct and intermediate paths. The third matched 35. The last two runs used two llvmpipe threads and one ImageMagick thread. The third ran after the other local tests finished.

The mismatch was on the first Wayland drag. The [direct recording](group-edge/slider-wayland/direct/motion.json) took 1136 ms to capture its first frame. Its [last held sample](group-edge/slider-wayland/direct/0-4.png) started at 1314 ms. The [intermediate recording](group-edge/slider-wayland/intermediate/motion.json) took its [corresponding sample](group-edge/slider-wayland/intermediate/0-4.png) at 440 ms. Both centers were 105 pt. Widths were 23 and 25 pt respectively. The two directories preserve all five images for that drag. The unequal sampling times prevent a rendering comparison. Trace the input and paint times on the next run before attributing the difference to the renderer.

## Overlapping toolbars

Open [Layers](../../../docs/integration.md#compare-overlapping-toolbars) with **A**. The [2× workbench](layers/workbench.png) shows four live views of the same artwork. The top row isolates each pair. The middle row places the right pair in front, then the left. The bottom row shows the matching 2× SwiftUI photographs from the [Mac field study](../../../docs/research.md#two-photographs-held-out-of-the-fit) when available. Its color values come from the display profile embedded in the Mac recording, converted to sRGB before loading into GlassImage. The [verifier](../../../scripts/verify-calibration-layers.py) checks both reference atlases against the originals and checks the visible reference tiles in fresh captures.

### Results on three photographs

The two 44 pt buttons in each pair have a joining distance of 32 pt. The pair centers are 72 pt apart horizontally and 16 pt apart vertically. Only the 8 pt gap at shifts 0, 32 and 64 pt has a matching native photograph. The text in the workbench is rasterized. The Mac field study used live type, so the verifier excludes text from these scores.

Each row averages nine positions, three per photograph. Errors are mean absolute channel differences out of 255. **Single** measures the faces of the isolated controls, excluding glyphs and edges. **Overlap** measures the intersection of the inner circles, excluding the green mark. **Crossing** measures the rim of each inner circle inside its neighbor. **Order error** compares the difference between the two orders with the same subtraction in SwiftUI, on the crossing mask. The last column gives the mean correlation of those two differences. See the [per-position results](layers/results.json) for both orders separately.

| Appearance | Blend | Single | Overlap | Crossing | Order error | Correlation |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Light | Original | 4.620 | 8.278 | 8.245 | 10.130 | 0.894 |
| Light | Falloff | 4.594 | 8.211 | 8.233 | 10.090 | 0.895 |
| Light | Filter | 4.620 | 8.291 | 8.263 | 10.434 | 0.881 |
| Light | Both | 4.594 | 8.221 | 8.247 | 10.387 | 0.882 |
| Dark | Original | 5.884 | 7.439 | 7.952 | 7.547 | 0.865 |
| Dark | Falloff | 5.864 | 7.427 | 7.937 | 7.527 | 0.865 |
| Dark | Filter | 5.884 | 7.416 | 7.799 | 7.309 | 0.876 |
| Dark | Both | 5.864 | 7.406 | 7.789 | 7.291 | 0.877 |

The filter has the larger effect on paint order. On the light coffee photo at a 64 pt shift, order error rose from 9.293 to 10.068 with filtering alone. With both controls enabled, light order correlation fell at all nine positions. In dark mode the combined edit lowered mean crossing error from 7.952 to 7.789, with a regression on the same coffee position. Keep the settings opt-in. The [filter sweep](#filter-by-appearance) tests intermediate amounts on the same crossings and stripes.

### Gap sweep and return

The Linux window used software Vulkan with Mesa llvmpipe on Debian 13. We captured 144 paused X11 windows across both appearances, four backdrops, two profiles and nine stops. Another 36 photo captures isolate each channel. The buttons and material share one gap. Stepping from 0 to 128 by 16 moves the artwork through 0, 16, 32, 48, 64, 48, 32, 16 and 0 pt. The gaps are 8, −8, 8, 32, 8, 32, 8, −8 and 8 pt respectively. All 256 returning live crops matched the corresponding forward crops byte for byte. A separate Wayland run matched the 144 X11 live crops for coffee across both appearances and profiles. These are paused comparisons. Continuous presentation, physical GPUs and native motion at changing gaps remain open.

We repeated all 180 X11 windows after switching the workbench reference images to sRGB. All 720 live crops matched the first pass. All 192 visible reference crops matched the converted SwiftUI images. The [Windows build](https://github.com/cloakyard/glassloom/actions/runs/48953350741) passed the calibration example tests and WARP readback. Those checks do not measure the Layers window on Windows.

The verifier checks the exposed artwork, button centers, isolated controls, sharp green marker and order of the crossing before scoring. Each lossless strip starts with five rows of the original four views. Subsequent rows store bytewise XOR differences for the combined edit, the four return positions against their forward counterparts, then the individual edits against the original positions on photos. The verifier reconstructs every recorded crop before checking the return.

### Repeat the comparison

Use 2×, standard contrast and transparency, a focused window and the pointer outside the specimen. Choose **Layers** and press **T** to sweep. Start at step 0 and use **N** for the eight subsequent stops. Keep the original window size and save the full client as PNG. Use names like `light-coffee-default-000.png` and `dark-text-tuned-128.png`. Use `coffee`, `chelsea` (Cat), `rocket` and `text`. Load the [two-control edit](group-edge/tuned.calibration) and use **B** at each stop for the default. For the optional channel comparison save `falloff` and `filter` in place of `tuned` for the three photo positions 000, 032 and 064. Set the named control to 1 and the other to 0. Leave group refraction scale at 1.

```sh
python3 scripts/verify-calibration-layers.py --capture target/frames --channels target/frames --output target/layer-results
python3 scripts/verify-calibration-layers.py --check-recorded
```

To rebuild the small workbench atlases from the original [light](../../interaction/field/light/swiftui/frames.webp) and [dark](../../interaction/field/dark/swiftui/frames.webp) recordings, run `python3 scripts/verify-calibration-layers.py --prepare-references`. The layout comes from [field.csv](../../../reference/groups/field.csv).

## Filter by appearance

The [paired profile](filter/paired.calibration) sets group edge falloff to 1 in both appearances. The filter is 32/255 in light and 255/255 in dark. We chose the strongest tested filter in each appearance that kept mean paint order error at or below the original mean and reduced both mean and peak displacement error in the outer 2 pt. This is an experimental choice for these fixtures. Both parameters still default to 0.

We used the [overlapping toolbars](#overlapping-toolbars) and [group edge](#group-edge-control) measurements on 2× X11 with software Vulkan. All runs kept group refraction scale at 1 and the gap at 8 pt. The 162 Layers windows cover three photographs at three shifts in both appearances and nine filter settings. The 594 Stripes windows cover the same settings and appearances at 33 successive 1 pt positions, including the return. The SwiftUI photo references use the sRGB conversion described above.

**Order** is the mean absolute error in the change when the groups swap paint order, averaged across nine photo positions. **Mean** and **Peak** describe the absolute error of the stripe displacement in the outer 2 pt, in points. **Rim** measures stripe color error. Order and rim are channel levels out of 255. Lower is better in every column. The original row has both controls at zero. Every numbered row has full falloff and the indicated filter byte.

| Filter | Light order | Mean | Peak | Rim | Dark order | Mean | Peak | Rim |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 10.130 | 0.228 | 0.426 | 8.209 | 7.547 | 0.335 | 0.483 | 7.835 |
| 0 | 10.090 | 0.111 | 0.260 | 8.004 | 7.527 | 0.188 | 0.325 | 7.609 |
| 32 | 10.105 | 0.114 | 0.247 | 7.991 | 7.499 | 0.171 | 0.311 | 7.586 |
| 64 | 10.138 | 0.120 | 0.234 | 7.978 | 7.474 | 0.156 | 0.299 | 7.566 |
| 96 | 10.151 | 0.116 | 0.221 | 7.948 | 7.435 | 0.149 | 0.285 | 7.507 |
| 128 | 10.164 | 0.116 | 0.222 | 7.907 | 7.390 | 0.141 | 0.283 | 7.417 |
| 160 | 10.196 | 0.118 | 0.230 | 7.878 | 7.355 | 0.145 | 0.287 | 7.340 |
| 192 | 10.246 | 0.117 | 0.231 | 7.860 | 7.332 | 0.148 | 0.287 | 7.286 |
| 224 | 10.307 | 0.114 | 0.229 | 7.849 | 7.313 | 0.148 | 0.297 | 7.251 |
| 255 | 10.387 | 0.120 | 0.239 | 7.824 | 7.291 | 0.154 | 0.344 | 7.176 |

In light mode, reducing filtering from 255 to 32 brought order error down from 10.387 to 10.105. Peak displacement error rose from 0.239 to 0.247 pt and rim error rose from 7.824 to 7.991. Four of the nine light positions still have higher order error than the original. In dark mode the full filter gave the lowest mean order and rim errors. The 128 setting gave lower displacement errors. At a 64 pt shift on Coffee, dark order error rose from the original 9.320 to 9.439 with full filtering. See the [per-position scores and stripe phases](filter/results.json).

### Check the profile in a running app

The [workbench](../../../docs/integration.md#tune-glass-by-appearance) at `7af8048b` loaded the paired file in [light mode](filter/light-load.png). Pressing **B** restored the original specimen. **S** still [saved both edits](filter/saved.calibration). After a second **B**, changing the desktop appearance selected the [dark profile](filter/dark-auto.png) without a reload. **R** followed by **S** [reset dark alone](filter/reset.calibration). Switching back to light retained the 32/255 edit.

We reloaded the saved pair and then tried a v1 file with both values set to 1. In ten Layers captures, all four live crops at Coffee step 0 matched the corresponding independent captures or original defaults exactly. The SwiftUI reference tiles also matched. In two Stripes captures, both recorded lanes and the live lane at step 0 matched the single-profile runs. The [Windows build](https://github.com/cloakyard/glassloom/actions/runs/48955261987) passed the profile and recording tests and D3D11 WARP readback. The sweep measures paused Linux rendering. Native moving text, changing gaps, timing and physical GPUs remain open.

### Reproduce the filter sweep

Use the focused 2× Linux workbench with the pointer outside the controls, standard contrast and transparency, and the default window size. For each appearance and each numbered row above, set `group.edge.falloff=1` and `group.edge.filter` to the filter byte divided by 255. Load the profile with **L**. Let the window repaint before saving each unscaled client PNG.

- In **Layers**, capture Coffee, Cat and Rocket at steps 000, 032 and 064. Use filenames like `light-coffee-32-000.png`, `dark-chelsea-128-032.png` and `dark-rocket-255-064.png`.
- In **Stripes** playback, start at step 00 and press **]** once between captures through step 32. Use names like `light-32-00.png` and `dark-255-32.png`.

The first run repeated an adjacent filter setting at light steps 23, 27 and 30. We repeated all nine settings at those steps with a longer wait. Only the three duplicates changed. The verifier rejects duplicate levels at each position, checks the fixed reference tiles and compares endpoints with the previous Linux runs. Each lossless WebP stores the bytewise XOR of the live crops against the falloff-only Layers crops or the fully filtered Stripes crops. The commands below rebuild the scores from new captures and regrade the committed crops respectively.

```sh
python3 scripts/verify-calibration-filter.py --capture target/filter-photos target/filter-stripes --output target/filter-results
python3 scripts/verify-calibration-filter.py --check-recorded
```

## Paired layer sweep

We loaded the [paired profile](filter/paired.calibration) in the 2× Layers workbench on Linux with software Vulkan. The [results](sweep/results.json) cover four backdrops, nine stops and two appearances. Across 72 windows per desktop, all 288 live crops from X11 matched Wayland byte for byte. The 128 returning crops on each desktop matched their forward counterparts, including the raster text and negative gap. This checks the same software renderer on two compositors.

The [capture plan](../../../reference/groups/layer-sweep.csv) keeps each pair centered as its two buttons move. At the five forward stops the artwork shifts by 0, 16, 32, 48 and 64 pt, with gaps of 8, −8, 8, 32 and 8 pt. The last four stops retrace these positions. At 2× the inner centers sit at horizontal offsets of ±(28 − gap) pixels. At a gap of 32 pt they cross horizontally. The masks follow both centers when measuring the overlap and the effect of reversing paint order.

### Below the toolbar

Only nine forward photo positions per appearance have matching [archived SwiftUI and Metal captures](../../interaction/field). The table gives the mean signed change from each renderer’s own bare backdrop, in sRGB channel levels out of 255. Negative values mean darkening. We sampled the first 6 pt directly below the right pair in isolation, using x = 160…383 and y = 144…155 of the 400 × 168 px crop. This band lies outside the nominal glass. The Linux bare background is the corresponding region of the source PNG. On Mac both the bare and toolbar crops use the same display profile converted to sRGB.

| Appearance | SwiftUI | Glassloom Metal | Glassloom Linux with paired profile |
| --- | ---: | ---: | ---: |
| Light | −0.626 | −0.145 | −0.145 |
| Dark | −0.495 | −0.017 | −0.017 |

The mean difference is less than a channel level. The table measures everything that reaches below the nominal shape, including edge coverage. It cannot establish a shadow blur radius or opacity. The Mac captures predate the paired profile. Repeat with the same settings and separate edge coverage from the shadow before changing any defaults.

### Reproduction

Load a copy of the paired profile with **L** in a focused 2× workbench with standard contrast and transparency. Use the bundled references. Press **A** and **T**. Capture the unscaled client area at step 000 and use **N** for the eight following stops through 128. Press **N** once more to return to 000 and **D** to advance the artwork. Record both appearances using names such as `light-coffee-paired-000.png` and `dark-text-paired-128.png`. Use `chelsea` for Cat and `rocket` for Rocket.

```sh
python3 scripts/verify-calibration-sweep.py --capture target/x11 target/wayland --output target/sweep
python3 scripts/verify-calibration-sweep.py --check-recorded
```

The verifier compares both desktops before storing a shared hash per window’s four live crops. The light WebPs preserve the bytewise XOR against the earlier fully filtered [Layers crops](layers). Dark matched those earlier captures exactly and reuses them. The regrade checks the saved pixels and hashes. It also checks the archived Mac window conditions and grades the 18 matched photo positions.

The [new Mac procedure](../../../docs/integration.md#capture-a-native-layer-sweep) needs a graphical 2× Mac. A Linux test used temporary fixture images to exercise the exporter and importer. All 144 test tiles matched and all 288 live crops stayed identical after sharing toolbar placement between the probe and workbench. Those test tiles are excluded from the recorded evidence. New SwiftUI and Metal measurements of text, moving gaps and the return remain open, along with continuous motion and hardware checks.

## Group shadow

The [shadow-only profile](shadow/shadow.calibration) sets `group.shadow=1` and keeps all other settings at their defaults. The [workbench](shadow/workbench.png) shows the two isolated groups, both paint orders and the corresponding SwiftUI rows. The [Metal patch](../../../patches/gpui-0.2.2-glass-group-shadow.patch) and [portable shader](../../../shaders/glass.wgsl) darken the backdrop along the lower contour. The effect follows the screen’s vertical axis even when the group itself is vertical. Full strength sets an upper bound of 1.25% darkening before coverage and rounding. This is an empirical fit to recorded photographs. The same photographs were used to evaluate it.

The [measurements](shadow/results.json) compare 18 forward positions with archived SwiftUI captures, nine per appearance. We subtracted the bare backdrop separately for each renderer. The outer arc score is the mean absolute difference between these changes in sRGB levels out of 255. We used the right group alone, on the outward lower quarter of each circle, at distances of 1 to 10 pt outside its nominal radius. This excludes both the joining region and the first point of edge coverage. The signed band below the toolbar uses the [earlier rectangle](#below-the-toolbar) and includes the keyline.

| Measure | Light default | Light shadow | Dark default | Dark shadow |
| --- | ---: | ---: | ---: | ---: |
| Outer arc error | 0.427 | 0.128 | 0.427 | 0.128 |
| Signed change below the toolbar | −0.145 | −0.597 | −0.017 | −0.469 |
| Isolated face error | 4.620 | 4.620 | 5.884 | 5.884 |
| Error inside the overlap | 8.278 | 8.280 | 7.439 | 7.447 |
| Error in the effect of swapping order | 10.130 | 10.117 | 7.547 | 7.486 |

The outer arc error decreased at every matched position. SwiftUI’s mean changes below the toolbar were −0.626 in light and −0.495 in dark. A later group can sample the earlier shadow. Overlap error rose at six positions per appearance and paint-order error rose at three light positions. Keep the default at zero. Repeat with independent images, moving groups and native hardware before changing the default.

### Reproduce the shadow measurements

Follow the [paired sweep procedure](#reproduction) with the shadow-only profile. Name captures like `light-coffee-shadow-000.png`. At step 000 in each scene and appearance, press **B** and capture a second window named like `light-coffee-default-000.png`. Press **B** again before continuing. Use a separate directory per desktop.

```sh
python3 scripts/verify-calibration-sweep.py --shadow --capture target/x11 target/wayland --output target/shadow
python3 scripts/verify-calibration-sweep.py --shadow --check-recorded
```

All 288 live crops on X11 matched Wayland byte for byte on software Vulkan at 2×. Each desktop also reproduced all 128 returning crops and all 32 original default crops sampled at step 000. In isolation, only the area below the centerline outside the nominal circles changed. The verifier saves all nine stops as lossless XOR strips against the [original default crops](layers). It checks the SwiftUI rows during capture and regrades the saved pixels and hashes offline. Use the [native sweep](../../../docs/integration.md#capture-a-native-layer-sweep) for the missing Mac positions and an actual Metal run.

### Renderer checks

The [first](shadow/regions/first/summary.json) and [repeat](shadow/regions/repeat/summary.json) Vulkan runs on llvmpipe each matched all 192 full, bounded and direct snapshot comparisons plus 144 standalone and mixed comparisons. The group cases include a shadow with both frost and refraction disabled. The separate moving-thumb benchmark copied 48.00% to 94.36% fewer pixels with bounded snapshots. At 1920 × 1080, median serialized times for full, bounded and direct output were 14.10, 8.79 and 5.05 ms in the first run and 13.70, 8.80 and 5.31 ms in the repeat. These are offscreen timings.

WGSL and generated HLSL passed the offscreen orientation, intensity, scope and clipping checks at 1×, 1.5× and 2× on llvmpipe. The [Windows run](https://github.com/cloakyard/glassloom/actions/runs/48962034973) passed the D3D11 WARP readback, including the shadow uniform and the probes above, inside and below a group. Physical GPU and fresh Metal measurements remain open.

## Group edge diffusion

The [profile](diffusion/diffusion.calibration) changes only `group.edge.diffusion`. On a 2× desktop, open the calibration example with a copy of that file. Press **A** for Layers, **L** to load and **S** to save. Leave the coffee photo at 0 pt. Capture the window, press **B** for defaults, capture again, then press **B** to restore and take the third capture. Repeat in dark mode.

The [workbench archive](diffusion/workbench) retains one complete RGB window per appearance and lossless XOR differences for the other five windows. The four live tiles matched across X11 and Wayland at every step. Loading the profile changed 1,578, 1,505, 3,349 and 3,482 pixels in light mode and 1,601, 1,504, 4,060 and 3,955 in dark mode. Switching back reproduced every edited tile exactly. Both saved profiles retained the setting.

The [WGSL](diffusion/wgsl-dark.json) and [translated HLSL](diffusion/hlsl-dark.json) offscreen reports matched on llvmpipe Vulkan in both appearances. The rim and its frame-to-frame change were closer to SwiftUI in all four motion studies. The [Metal comparison](../../../docs/research.md#diffusion-at-the-group-edge) includes the paint-order tradeoff. The [renderer run](diffusion/regions/summary.json) checks equivalent outputs across capture paths. Software timings do not establish a hardware frame budget.

### Reproduce the diffusion measurements

```sh
python3 scripts/verify-group-diffusion.py
python3 scripts/verify-regions.py evidence/linux/calibration/diffusion/regions --direct --ordinary --finish --sampling --check-recorded
python3 scripts/check_wgsl.py evidence/macos --group-diffusion target/wgsl-light.json
python3 scripts/check_wgsl.py evidence/macos/dark --group-diffusion target/wgsl-dark.json
python3 scripts/check_wgsl.py evidence/macos --hlsl --group-diffusion target/hlsl-light.json
python3 scripts/check_wgsl.py evidence/macos/dark --hlsl --group-diffusion target/hlsl-dark.json
```

To replace the workbench recording, pass `--workbench target/captures` to the first command. Put `profile.txt` and the six full-window PNGs in each of `x11/` and `wayland/` under that directory. Name each PNG by appearance and state, for example `dark-on.png`, `dark-off.png` and `dark-restored.png`. To replace the Metal recording, use `--archive` with the output of `scripts/replay-metal`.

## Slider capture timing

We repeated the [two-CPU test](#separate-slider-timing-check) in light mode at 2× on llvmpipe after adding the group shadow. The standalone slider uses the default profile. The first run compressed each frame during capture. The next run kept uncompressed RGB in memory until after release, then saved the PNGs. Both used 64 drags, two launch orders and the direct and intermediate renderers. The screenshot programs read the same window or rectangle in each run. All eight settled images in the second run matched a separate PNG capture in RGB.

| Desktop | Median capture time with [inline PNG](slider-capture/png.json) | Median with [deferred encoding](slider-capture/ppm.json) | Starts over 60 ms late, before → after |
| --- | ---: | ---: | ---: |
| X11 | 53.55 ms | 26.85 ms | 7 → 2 of 160 |
| Wayland | 34.90 ms | 21.78 ms | 3 → 0 of 160 |

**Both runs failed the timing check.** X11 still had one late sample on each rendering path. Its longest capture in the second run took 149.09 ms. These intervals measure the capture command. They cannot identify the exact moment it read the pixels or establish display latency.

The linked reports preserve all 320 screenshot intervals for each run. The motion checks still require screenshots. In a separate inspection of the live captures, 35 of 36 held and released image pairs matched in the first run and all 36 matched in the second. Two first samples in the first run and three in the second missed the requested center by more than 1 pt, all on X11. All later centers were within 1 pt. Stretch appeared in 62 of 64 drags and then all 64. Recoil appeared in all 64 each time. Trace pointer delivery and paint separately before attributing early misses to the renderer.

### Matching a screenshot to a paint

A separate light-mode replay used the [paint tags](../../../ports/linux/examples/slider_trace.rs) with the standard five screenshot times. The [Wayland trace](slider-capture/wayland/summary.json) reached the target in seven of eight first captures. On the seventh drag GPUI received the last move at 16.383 ms, published 20% at 16.431 ms and painted frame 291 at 24.233 ms. The 32.08–57.23 ms capture still contained frame 290 at 117.5 pt. The next capture started at 60.08 ms and showed frame 291 at 105 pt. The application had already painted the requested position when the first readback started. The trace cannot separate GPU submission, compositor presentation and screenshot sampling.

The [first X11 attempt](slider-capture/x11-interrupted.json) had a 69.43 ms gap between two moves in the second drag. The verifier requires less than 60 ms, so we excluded this attempt from the motion comparison and repeated it after the archive checks finished.

The [X11 repeat](slider-capture/x11/summary.json) reached the target in all eight first captures. Median time from the final input command to CPU paint was 8.588 ms on X11 and 5.974 ms on Wayland. These are separate software runs. Use `python3 -m unittest discover -s scripts -p test_slider_load.py` to regrade the two archived traces and timing reports. Use `./scripts/compare-linux --slider --trace` to run the full set of schedules in both appearances.

A [follow-up trace](../../../docs/research.md#wayland-slider-presentation) pairs each paint with Wayland presentation feedback. One screenshot ended 4.25 ms before Sway presented the target. Another overlapped presentation. [Inspect the 320 timed captures](../../../docs/integration.md#linux-renderer-studies) or [read the timings](../../interaction/slider/presentation/summary.json).
