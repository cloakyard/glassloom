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
