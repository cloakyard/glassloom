# Preserving color behind small text

Use [small-text protection](../../../docs/integration.md#choose-a-standard-material) when content moves under primary or secondary labels. The previous version could wash out the backdrop. On the original [SwiftUI chart](../material-contrast/README.md), the average absolute color error of the protected face fell from **20.95 to 8.09** levels out of 255. The unprotected finish still measures 6.60. The option remains off by default.

## Chart results

The [replay](results.json) compares the same five thicknesses across seven live configurations in light and dark appearances. Every configuration must improve both the four interior samples per row and the two horizontal strips that cross color boundaries. The verifier also compares ordinary, increased-contrast and solid frames pixel for pixel with the [previous study](../material-text/README.md). Turning protection off restores the original frame.

| Backdrop | Face error before | Face error now | Strip error before | Strip error now | Lowest primary | Lowest secondary |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 20.95 | 8.09 | 21.43 | 10.42 | 5.60∶1 | 4.83∶1 |
| Swapped | 21.38 | 9.89 | 21.49 | 10.84 | 5.33∶1 | 4.74∶1 |

The lowest protected solid samples measured 7.35∶1 and 4.58∶1. Compare the [original](../material-text/mac/dark/protected.png) and [revised](mac/dark/protected.png) dark treatments. On Ultra Thin, the default secondary swatch measures 3.68∶1 on the bright band. The revised option raises it to 4.83∶1 while preserving more of the underlying color.

On December 30, 2026, the following runs passed 154 protection states. A separate [406-state regression suite](../material-finish/README.md) passed on the same builds. Some Web frames occur in both suites.

- [macOS 27.3.1](mac/host.txt) on Apple M2 Max used scripted keys in a hidden Metal window at 2×. The SwiftUI reference used the same OS and Xcode 27.3.
- [Windows 11 ARM](windows/host.json) in UTM used SendKeys on D3D11 at 96 DPI. [Ubuntu 26.10 ARM](ubuntu/host.json) in UTM used xdotool on X11 at 1× under Xvfb and software Vulkan.
- Playwright drove the [extracted Web preview](../../performance/control-usage/README.md#web) on that Mac. Chromium 161 ran software WebGPU and WebGL 2 at 1× and 2×. Firefox 162 and WebKit 27.2 ran the opaque fallback at 1× with both GPU paths disabled.

## Rendered labels

The [browser study](../../../site/scripts/test-material-photos.mjs) placed a 15 px title and a 13 px subtitle on each live material. It sampled five positions each of four [photographs](../../../reference/groups/) and a black-and-white boundary. Each position triggered one backdrop paint. All 100 switches to protection reused the cached image. Dark Thick and Ultra Thick needed no correction and kept identical pixels. The other faces changed at every switch.

| Role | Labels tested per setting | Below 4.5∶1 by default | Below 4.5∶1 with protection | Minimum before | Minimum with protection |
| --- | ---: | ---: | ---: | ---: | ---: |
| Primary | 500 | 18 | 0 | 3.96∶1 | 4.91∶1 |
| Secondary | 500 | 44 | 0 | 3.52∶1 | 4.63∶1 |

The [results](photos/results.json) use both software GPU paths in Chromium at 2×. White-on-black and black-on-white masks agree on 763 fully covered title pixels and 360 subtitle pixels per label. Each pixel is compared with the same position in a second capture with the label hidden. The packer checks registration on all uncovered pixels, then saves the masks, glyph interiors and registration borders in a lossless [atlas](photos/pixels.png) indexed by [capture](photos/captures.json). A second run that repainted the background at every toggle produced an identical atlas.

These are sampled positions. Continuous motion, physical display timing, transitions during system preference changes, glyph edges, wide-gamut compositing and user-defined colors require separate checks. Residual stripes and narrower transitions than SwiftUI remain open.

## Why the color limit works

The [Rust](../../../crates/glassloom/src/material.rs) and [Web](../../../ports/web/material.mjs) implementations adjust the tint and tone before drawing. They keep the blur and saturation, with no extra shader samples or readback. The earlier calculation limited every saturated color channel independently. The new calculation bounds their combined contribution to text contrast.

Measure normalized sRGB distances from black in dark appearance and from white in light appearance. Let `x` be a channel of the blurred backdrop and `y` its RGB mean with weights 0.2126, 0.7152 and 0.0722. Let `w = 1 − tint`, `b` be tint times the tone distance, and `s` the resolved saturation between 0 and 2. The neutral distance limit `L` is the corresponding table entry divided by 255.

| Appearance | Ultra Thin | Thin | Regular | Thick | Ultra Thick | k |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dark | 99 | 96 | 92 | 83 | 75 | 0.75 |
| Light | 104 | 91 | 79 | 61 | 45 | 0.50 |

The three constraints are `b + w ≤ L`, `ws ≤ L` and `kws² ≤ L`. Before quantization, each channel distance is at most `z = L − w + w(y + s(x − y))`. The first two constraints put this upper bound between zero and `1.5L`, including when the actual distance clips to zero.

Set `d = 1 − z/L`. With the same channel weights, `E[d] = w(1 − y)/L`. Since a channel is in [0, 1], its weighted variance is at most `y(1 − y)`. Consequently,

```text
E[d²] = (w/L)² ((1 − y)² + s² Var(x))
      ≤ (w/L) max(1, s²) E[d]
E[d − k d²] ≥ 0
```

For each possible 8-bit face distance `n`, the Rust test checks both ink roles. It bounds the channel margin `(lighter + 0.05) − 4.5(darker + 0.05)` in linear light from below by a positive scale times `d − k d²`. It tests the maximum of the quadratic for `d ≤ 1 − (n − 0.51)/(255L)` and allows 2.5 adverse levels in the composited ink. The scale is common to the three channels, so their weighted sum has nonnegative margin under these rounding assumptions. The independent Web tests exercise 976 distinct RGB backgrounds across both roles, both appearances, five thicknesses and 27 profile combinations.

## Repeat the checks

Run the following commands from the repository root in the [prepared environment](../../../docs/integration.md).

```sh
python3 scripts/verify-material-text.py --balanced
python3 scripts/verify-material-photos.py
python3 scripts/test_material_contrast.py
cargo test --locked -p glassloom --lib material::
node site/scripts/test-profiles.mjs
```

To capture new chart frames, follow the [earlier replay steps](../material-text/README.md#repeat) and pass `--balanced` with `--check`. To measure a freshly extracted preview with Playwright and Chromium, set `GLASSLOOM_WEB_PACKAGE` to the extracted glassloom-web directory.

```sh
node site/scripts/test-material-photos.mjs target/material-photos
python3 scripts/verify-material-photos.py --pack target/material-photos --folder target/material-replay
```
