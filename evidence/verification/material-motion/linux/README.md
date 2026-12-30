# Moving text on five Linux materials

**All 1,280 protected labels cleared 4.5∶1.** The lowest reading was 4.5823∶1 for secondary text on a solid surface. The moving glass minimum was 4.6299∶1. The Ubuntu run also exposed a font problem. Medium and semibold requests both produced regular text.

## What changed

When the Linux system font alias was missing, GPUI discarded the requested weight during fallback. Ubuntu supplies several weights in one variable font file. The renderer also used the default instance of that file for every weight. The [Linux text patch](../../../../patches/zed-linux-variable-weight.patch) preserves the requested system weight and gives each variable instance its own cached font ID. Shaping, glyph metrics and rasterization use the selected weight. Static families still select an available face.

### Before

![Regular text on all five glass plates in the original Ubuntu capture](regular-fallback.png)

### After

![Semibold Day trip and medium Today over identical plates on Ubuntu](coffee.png)

The [original masks](regular-masks.png) contained 159 fully covered title pixels and 86 subtitle pixels. The [new masks](masks.png) contained 460 and 168. The original subtitle missed the minimum of more than 100 pixels per role. The test still applies that threshold and includes every fully covered pixel in its contrast measurement. The blank half of every frame matched the original byte for byte. The wider mask window accommodates DejaVu Sans Bold on Debian.

| Setting | Frames | Labels | Lowest primary | Lowest secondary |
| --- | ---: | ---: | ---: | ---: |
| Live glass | 80 | 800 | 4.9139∶1 | 4.6299∶1 |
| Increased contrast | 16 | 160 | 13.8896∶1 | 7.9321∶1 |
| Opaque | 16 | 160 | 7.3539∶1 | 4.5823∶1 |
| Both | 16 | 160 | 13.8896∶1 | 7.9321∶1 |

![Dark materials over the moving black and white boundary](split.png)

## Measurement conditions

On December 30, 2026, Ubuntu 26.10 ARM64 ran in UTM 5 on an M2 Max with macOS 27.3.1. The [X11 window](../../../../crates/glassloom/examples/material_motion.rs) ran at 2× on a private Xvfb display with Mesa 26.2.4 lavapipe. A driver program stepped through all frames without keyboard, mouse or touch input. The [shared scene](../../../../crates/glassloom/examples/material/motion.rs) is also used by the [Metal replay](../metal/README.md). That replay's pixel digest and measurements remained identical after the code was shared.

Each frame shows five material thicknesses. The top row uses a 15 pt semibold title and 13 pt medium subtitle from the surface’s primary and secondary inks with `.protect_text(true)`. The second row supplies the same glass without text. The [reader](../../../../ports/linux/material_motion.py) waits for both embedded frame numbers before advancing. The [grader](../../../../scripts/verify-material-motion.py) verifies both masks, paired sample positions, moving live plates, steady opaque plates and foreground contrast. The [sample atlas](samples.png) retains 401,920 label pixels with their matched backgrounds and registration strips. See the [settings and offsets](capture.json) and [minimum ratios](results.json).

The [font test](../../../../ports/linux/tests/system_weight.rs) resolved Ubuntu weights 400, 500, 600 and 700 in both orders, retaining each ID after refreshing the family cache. A separate static IBM Plex Sans pair resolved 400 and 600. See the [test output](weights.txt). In the [66 shaping samples](glyphs.csv) the regular and emphasized Latin widths now differ at all three scales. All [198 layout measurements](layout.csv) remained identical to the [earlier Ubuntu run](../../typography/desktop/ubuntu-layout.csv) and passed the [SwiftUI bounds check](../../typography/native/Reference.swift). Repeating [Help routing](../../help-routing/README.md#guide-destinations) left all 108 X11 and Wayland steps unchanged.

The settings came from the public surface options. Desktop preference changes, real display timing, physical touch and other font sets remain open. Contrast here excludes antialiased edges and rounded corners. The VM uses software Vulkan.

## Shared desktop capture

After moving the chart into a [single Linux and Windows example](../../../../crates/glassloom/examples/material_motion.rs), we rebuilt the ARM64 executable and repeated both Linux runs. On Ubuntu 26.10 in UTM and Debian 13 in a container, each complete 130-frame RGB stream matched its respective earlier SHA-256. This includes both masks and every background pixel. The [Windows capture](../windows/README.md) uses the same frame sequence and separate font masks.

## Repeat on Linux

Follow the [Linux setup](../../../../docs/integration.md#linux-03) first. Use a host with Xvfb, xauth, dbus-run-session, Mesa Vulkan drivers, Python 3, Pillow and NumPy. Choose a new output directory.

```sh
scripts/prepare-linux
cargo test --locked --manifest-path ports/linux/Cargo.toml --test system_weight
cargo build --locked --manifest-path ports/linux/Cargo.toml --example material_motion
scripts/capture-material-linux ports/linux/target/debug/examples/material_motion target/linux-motion
python3 scripts/verify-material-motion.py --linux --pack target/linux-motion --folder target/linux-graded
```

On Ubuntu with the variable Ubuntu family installed, add `-- --include-ignored --nocapture` to the font test. To recheck the archived pixels and typography from any platform, run the following from the repository root.

```sh
python3 scripts/verify-material-motion.py --linux
python3 scripts/test_material_motion.py
python3 evidence/verification/typography/desktop/check.py evidence/verification/material-motion/linux/glyphs.csv
```
