# Glass effect on an active capsule

On December 28, 2026, all 168 offscreen comparisons passed the existing [SwiftUI optical limits](../../../scripts/glass_replay.py). The 24 cases per renderer use Clear and Regular, Aqua and Dark Aqua, standard and increased contrast, and three backdrops. Each 248 × 76 pt capsule has a 38 pt radius. The native captures used active key windows on [macOS 27.2.1 (26B131)](../../macos/conditions.json) at 2× with standard motion and transparency, at rest without input.

The [grader](../../../scripts/verify-glass-effect.py) registers the crop on the native image. It measures the face excluding the label and the outer 2 pt rim separately. It also checks the junction of the straight and curved edges on Regular and increased-contrast capsules, and stripe displacement on Clear. The [results](results.json) preserve the maximum error per region instead of averaging across states. No opaque fallback counts as glass.

| Active rendering path | Clear face / rim | Regular face / rim | Increased contrast Clear face / rim | Increased contrast Regular face / rim |
| --- | ---: | ---: | ---: | ---: |
| [Metal, M2 Max](metal/manifest.json) | 3.798 / 6.298 | 5.409 / 8.615 | 1.645 / 3.161 | 2.970 / 6.024 |
| [Linux WGSL](wgsl/manifest.json) and [ordinary pipeline](ordinary/manifest.json) | 3.783 / 6.276 | 5.553 / 8.639 | 1.626 / 3.154 | 3.015 / 5.932 |
| [Windows VirtIO](../../windows/arm64/virtio/capsules.json) | 3.798 / 6.297 | 5.408 / 8.615 | 1.645 / 3.160 | 2.970 / 6.024 |
| [Windows WARP](../../windows/arm64/warp/capsules.json) | 3.798 / 6.298 | 5.482 / 8.556 | 1.645 / 3.161 | 2.922 / 5.985 |
| [WebGPU](../../web/glass/results.json) | 3.797 / 6.298 | 5.402 / 8.633 | 1.645 / 3.160 | 2.968 / 5.999 |
| [WebGL 2](../../web/webgl/results.json) | 3.797 / 6.298 | 5.398 / 8.632 | 1.645 / 3.160 | 2.966 / 6.001 |

Numbers are maximum mean absolute RGB differences out of 255. The new Metal run used macOS 27.3.1 (26C91) with the GPUI build’s shader and quad layout. Both new Debian 12 ARM64 software Vulkan runs used llvmpipe Mesa 22.3.6. Their 24 RGB frames agreed exactly. The [Windows 11 ARM64 guest](../../windows/arm64/README.md) supplied the two D3D11 readbacks. Chromium 161 SwiftShader supplied both Web graphics paths. The browser archives still flag dark increased-contrast Regular against the earlier Metal image. The new Metal and WebGPU interiors differ by 0.009/255 in that case.

## Linux window recheck

The [two new window runs](windows.json) used Debian 13 ARM64, Mesa 25.0.7 software Vulkan and the isolated GTK settings portal on X11 and Wayland. The two [35-frame strips](dark-2-material.png) matched byte for byte. At 2× on dark standard-contrast Regular tonal steps the current rim measured **7.598675**, just below the unchanged 7.6 limit. The [earlier recording](../../interaction/desktop-preferences/dark-2-material.png) measures 7.657591. Face and shoulder errors fell from 4.369 and 9.240 to 4.292 and 8.984.

**The separate historical pixel identity check remains open.** Compared with the [older fixed-region control](../../interaction/desktop-preferences/baseline/dark-2-material.png), the maximum channel differences were 1 for Frosted, 2 for standard Regular and 1 for edited Regular. The exact equality requirement in [the original test](../../../scripts/verify-desktop-preferences.py) still rejects the fresh recording. The archived baseline and its thresholds are unchanged. The current two compositors agree, and each refocused preset restored its own pixels.

## Motion, preferences and limits

GlassSurface is decorative. Its host owns hit testing, focus and accessibility. The [switch](../../../crates/glassloom/src/switch.rs) uses a raised lens while held. The grader replays measurements of [Mac pointer, key and assistive input](../../interaction/switch/results.json), two-way Linux drags, [Windows held and released widths](../../interaction/forms/windows/light/drag-width.json), and 120 [phone and tablet WebGL 2 samples](../press-parity/README.md) against iOS and iPadOS 27.3 simulator recordings. At the four switch stops the largest center and span differences on Web were 3.33 and 1.33 pt. During reduced-motion transit the largest center discrepancy was 15.5 pt because the Web cap follows contact directly. That behavior remains open.

The [Mac tint study](../../macos/preferences/results.json) covers five system tint positions and restoration after Reduce Transparency. The [Linux study](../../interaction/desktop-preferences/README.md) also checks contrast changes under contact. These are representative comparisons. General interactive modifiers, additional contours, tint controls on other systems, hardware browser input, speech and continuous presentation timing still need independent checks.

## Repeat

The first two commands regrade the saved images on a host with NumPy and Pillow. For fresh desktop captures use Docker, Xcode, the prepared Linux checkout and the GPUI build output directory containing `scene.h` and `stitched_shaders.metal`. Windows and browser inputs remain the reviewed recordings.

```sh
python3 scripts/verify-glass-effect.py
python3 -m unittest scripts.test_glass_effect
work=$(mktemp -d)
docker build -f scripts/vulkan.Dockerfile -t glassloom-vulkan .
docker run --rm -v "$PWD:/study:ro" -v "$work:/out" glassloom-vulkan python scripts/check_wgsl.py --web-capsules --save-capsules /out
scripts/compare-linux --glass-effect-windows "$work/windows"
python3 scripts/verify-glass-effect.py --capture "$work" --dark-windows "$work/windows" --metal-build "$GPUI_OUT_DIR"
```
