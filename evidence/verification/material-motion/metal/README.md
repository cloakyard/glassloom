# Moving text on five Metal materials

**All 1,280 protected labels cleared 4.5∶1.** The window now supplies a single contrast setting to foreground selection and glass rendering. That removed 1,920 repeated AppKit preference reads across 128 frames. All eight launches produced the same pixels.

The [fixture](../../../../reference/material-motion-metal.rs) puts a 15 pt semibold title and a 13 pt medium subtitle on each of five standard material thicknesses. From left to right they run from Ultra Thin through Ultra Thick. The second row repeats each moving surface without the label, in the same Metal scene. The small marks above each row encode the frame number.

![Light materials over a coffee photograph, with the matching blank plates below](coffee.png)

![Dark materials over the moving black and white boundary](split.png)

## What the checks cover

On December 30, 2026, an Apple M2 Max running macOS 27.3.1 (26C91) drew a hidden 800 × 160 pt window at 2×. The test drives the [same sequence as Web](../README.md) using eight consecutive positions per scene and forced local light and dark appearances. There is no keyboard, pointer or touch input. Each row uses the public `GlassMaterialSurface` with `.protect_text(true)`.

| Setting | Frames | Labels | Lowest primary | Lowest secondary |
| --- | ---: | ---: | ---: | ---: |
| Live glass | 80 | 800 | 4.9083∶1 | 4.6715∶1 |
| Increased contrast | 16 | 160 | 13.8896∶1 | 7.9321∶1 |
| Reduced transparency | 16 | 160 | 7.3539∶1 | 4.5823∶1 |
| Both | 16 | 160 | 13.8896∶1 | 7.9321∶1 |

The [grader](../../../../scripts/verify-material-motion.py) checks opposite [text masks](masks.png), matching blank regions and the paired frame counters. Each plate supplies 691 primary and 241 secondary fully covered glyph pixels. The [samples](samples.png) retain both the text and its background, plus a registration strip on each side. All five plates had to change under moving content when live and stay still when opaque. See the [scores](results.json) and [frame settings](capture.json).

A [test helper](../../../../reference/material-motion-metal.m) simulates the two preference getters only inside the disposable process. It posts to the local NSWorkspace notification center outside the render callback. The normal window observer had to pick up all 12 preference transitions before the next draw. System Settings stayed unchanged.

## Cost of selecting text colors

The [paired measurements](comparison.json) compare the contrast reader in `ec873ef9f` with the window snapshot, using the same GPUI build. Both the crate and GPUI used optimization level 2 in the development profile. Each executable ran four times, alternating launch order. In each launch, before installing the simulated settings, the probe discarded two warmups and timed 16 batches of 50,000 calls to `GlassMaterialSurface::foreground` with standard contrast and transparency. Inputs and outputs passed through Rust's `black_box`.

| Measurement | Direct AppKit reads | Window snapshot |
| --- | ---: | ---: |
| Median ns per foreground lookup across 64 batches | 14.62 | 5.95 |
| Contrast getter calls per frame during the replay | 15 | 0 |

The 15 calls came from five text colors and ten surface paints. The window still reads the system setting on creation and on display notifications. The benchmark isolates CPU time for choosing colors. It excludes layout, rendering and display delivery.

The separate full [Mac inspection suite](../../../../docs/agent-inspection.md#inspect-native-controls-on-macos) passed 447 scenarios and 32,668 checks across 16 scenes. It used simulated input at 2× in light appearance with standard contrast and motion. Physical input, changes from System Settings, VoiceOver, display latency and the remaining optical differences from SwiftUI need separate measurements.

## Repeat

Regrade the saved results with Python, NumPy and Pillow.

```sh
python3 scripts/verify-material-motion.py --metal
python3 scripts/test_material_motion.py
```

For new captures use the [Mac inspector prerequisites](../../../../docs/agent-inspection.md#inspect-native-controls-on-macos), a 2× display, standard contrast and transparency, and a checkout containing the baseline commit. Use a fresh output path. Omit `--compare` for a single replay on a shallow checkout.

```sh
python3 scripts/capture-material-metal.py target/moving-material --compare
python3 scripts/verify-material-motion.py --metal --pack target/moving-material --folder target/moving-labels
python3 scripts/inspect-macos.py suite --jobs 3 --capture failure
```
