# Pinned scroll edges on desktop

The [shared Rust bar](../../../../../crates/glassloom/src/collection/bar.rs) now keeps the vertical fade stationary as rows slide underneath. It reaches 10 pt past the bar where space permits. The extension leaves hit testing unchanged. Hard edges use an ordered, non-refracting blur, a neutral tint and one physical pixel of separation. The separator remains at rest. Horizontal bars leave the row visible. An explicit opaque backing or standard material remains available.

## What changed on the Mac

Each number is the mean absolute difference per sRGB channel, from 0 to 255, for one pane and appearance over 27 matched poses. The controls sit outside the sampled lines. All measurements use the same [SwiftUI reference](../README.md) and bar sizes.

| Pane | Light before | Light now | Dark before | Dark now |
| --- | ---: | ---: | ---: | ---: |
| Soft, 44 pt above and below | 19.518 | 0.311 | 17.195 | 0.366 |
| Soft, 56 pt above and 72 pt below | 11.345 | 1.319 | 5.910 | 0.771 |
| Soft horizontal | 40.158 | 0.223 | 23.521 | 0.223 |
| Hard, 44 pt above and below | 62.235 | 0.289 | 82.504 | 1.059 |
| Hard, 56 pt above and 72 pt below | 43.387 | 0.983 | 60.742 | 0.923 |
| Hard horizontal | 47.027 | 0.223 | 11.785 | 0.223 |

The [baseline](before/results.json) replaces just the bar implementation with revision `374ab2d26` in the isolated inspector workspace. The [current Metal recording](mac/results.json) also includes a pane with the asymmetric insets swapped. Compare [soft](mac/light-14.png) and [hard](mac/light-41.png) edges at the same offset. The thin row of squares records the step number and hit counts.

## Desktop checks

On December 29, 2026 the [Rust scene](../../../../../crates/glassloom/examples/scroll_bars/edge_profile.rs) displayed the four 320 pt tracks from [SwiftUI](../../../../../reference/interaction/EdgeProfile.swift) with identical swatches and markers. Light used left-to-right layout and Dark used right-to-left layout. Each platform exercised 108 settled offsets, including 32 repeated poses and 192 activations. At the beginning, middle and end of each sequence the eight controls each received one click and one Space activation.

| Renderer | Scale | Largest Light pane mean | Largest Dark pane mean | Largest channel difference |
| --- | ---: | ---: | ---: | ---: |
| [Apple M2 Max, Metal](mac/results.json) | 2× | 1.319 | 1.059 | 14 |
| [Linux ARM64, Mesa Vulkan](linux/results.json) | 1× | 1.659 | 0.918 | 14 |
| [Windows 11 ARM64, D3D11](windows/results.json) | 1× | 1.338 | 0.895 | 14 |

- On macOS 27.3.1 (26C91), [hidden GPUI windows](../../../../../reference/interaction/EdgeProfile.rs) used simulated activation, explicit GPUI focus, focus traversal and dispatched events. The recorder set the test application's appearance through AppKit. Transparency and contrast were standard.
- The Linux ARM64 container ran Debian 13 under X11 on Xvfb, using Mesa 25.0.7 llvmpipe and a private D-Bus session. The AT-SPI tree exposed the eight button names and roles and showed focus on the last button at every checkpoint. The first attempt used an invalid X11 Space keysym. The archived rerun used lowercase `space` and passed all keyboard actions. See the [Light](linux/light/tree.json) and [Dark](linux/dark/tree.json) observations.
- The Windows 11 ARM64 guest ran build 26300 under UTM with a Red Hat VirtIO GPU 3D controller. The 96 DPI [Light](windows/light/observations.json) and [Dark](windows/dark/observations.json) runs sent client clicks, Tab and Space to the active example window. The executable had SHA-256 `5ed1417738aceb69c05fbca90003ee90487d456f7d457924fe17e163c045243f`. UI Automation and guest presentation timing were not measured.

The [grader](../../../../../scripts/verify-desktop-edges.py) samples a 320 pt line 12 pt inside each pane. It compares the two strips and the first 8 pt outside each, using the Web study's limits of 2 mean and 22 peak for vertical edges and 1 mean and 2 peak for horizontal edges. At 1× it averages each pair of 2× reference samples. The unobscured center must also match within two levels. Each packed PNG holds five rows per pose, one per pane plus a line through the status markers.

On Metal and D3D11 the Light hard edge changed by up to seven levels in the last 12 pt when the adjacent status tiles changed. [Moving only the tiles 48 pt away on the Mac](spaced/results.json) made all 32 repeated profiles identical. The blur can sample nearby content outside the pane. This remains worth testing against neighboring artwork. These checks do not measure inertial timing, physical touch, arbitrary photographs, individual button materials or spoken output.

## Repeat

Use Python with NumPy and Pillow. The default command checks the archives without building or opening windows. The next commands capture on a logged-in Retina Mac with the repository Rust toolchain. Supply fresh directories.

```sh
python3 scripts/verify-desktop-edges.py
python3 scripts/verify-desktop-edges.py mac --capture --frames target/edges-mac
python3 scripts/verify-desktop-edges.py spaced --capture --frames target/edges-gap
python3 scripts/verify-desktop-edges.py before --capture --frames target/edges-before
```

In the configured Linux test container, build `scroll_bars` and `fixture_pointer` with the locked Linux manifest. Run as the test user, with `/build` as the Cargo target and a writable output directory.

```sh
export GLASS_SCALE=1 GLASS_SCROLL_BARS=1 GLASS_FIXTURE_POINTER=/build/debug/examples/fixture_pointer
for theme in light dark; do
    export GLASS_APPEARANCE=$theme GLASS_EDGE_PROFILE=ltr
    if [ "$theme" = dark ]; then export GLASS_EDGE_PROFILE=rtl; fi
    mkdir -p "/evidence/$theme"
    dbus-run-session -- bash scripts/ubuntu-software-vulkan bash ports/linux/capture x11 "/evidence/$theme" /build/debug/examples/scroll_bars
done
python3 scripts/verify-desktop-edges.py linux --frames /evidence
```

On an unlocked Windows desktop at 100% scale, start with Light apps. Build `scroll_bars` with `windows-glass` and install `ports/windows/requirements.txt`. The recorder temporarily selects Dark for the second sequence and restores the prior appearance.

```powershell
python scripts/record-scroll-bars-windows.py target/debug/examples/scroll_bars.exe target/edges-windows --edges
python scripts/verify-desktop-edges.py windows --frames target/edges-windows
```
