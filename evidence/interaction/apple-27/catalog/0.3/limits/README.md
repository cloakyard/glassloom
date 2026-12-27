# Slider limits on iPhone, iPad and Web

On December 27, 2026, Xcode 27.3 ran three directed SwiftUI tests on [iPhone 17](iPhone/interactions.json) and [iPad A16](iPad/interactions.json) simulators with iOS and iPadOS 27.3 (24C64). All 12 executions passed, covering both appearances on each device. Each run used XCTest synthetic input, standard transparency, contrast and motion.

- **Button** registered a hold, cancelled a drag far outside, accepted the next tap and double tap and ignored a disabled tap.
- **Menu** exposed a disabled action and accepted an enabled one. Dismissing the long-press menu outside preserved the count. Reopening it and choosing Pin advanced the count. See the [phone](<iPhone/light/testContextMenu Long press menu.png>) and [tablet](<iPad/dark/testContextMenu Long press menu.png>) captures.
- **Slider** started at 50% and moved beyond each stop on a 280 pt field with a quarter-step range. After each release, the value label showed [100%](<iPhone/light/testBoundedSlider Upper limit.png>) or [0%](<iPad/dark/testBoundedSlider Lower limit.png>). All eight measurements put the settled center 18.5 pt from the corresponding edge.

## Compare the packaged slider

The [Web replay](../../../../../../site/scripts/test-slider-endpoints.mjs) mounts the packaged control in Chromium with a coarse pointer. It uses the [documented timeline colors](../../../../../../ports/web/README.md) on white and black and leaves the control geometry at its defaults. Both directions passed at 402 × 874 CSS px at 3× and 820 × 1180 at 2× in each appearance. The [eight runs](web.json) cover 16 touch drags and 24 resting images. Each drag produced one change at release.

| Measurement | SwiftUI simulator | Chromium |
| --- | --- | --- |
| Center from left at 0% and 100%, left-to-right | 18.5 and 261.5 pt | 18.5 and 261.5 CSS px |
| Settled cap | White span 36–37 × 24 pt | Bounds 37 × 24 CSS px |
| Rail height | 17–19 pixels at 3× and 12 at 2× | 18 pixels at 3× and 12 at 2× |
| Filled rail center, light and dark | #0088FF and #0091FF | #0088FF and #0091FF |
| Empty rail center, light and dark | #E6E6E6 and #191919 | #E6E6E6 and #191919 |

**Why compare pixels as well as layout.** The [earlier Web run](web-before.json) placed the thumb center at 19 and 262 CSS px in dark screenshots, even though the browser reported the expected 18.5 and 261.5 in layout. At 3×, the white cap spanned 110 device pixels. The [shared CSS](../../../../../../ports/web/layout.css) now subtracts half the thumb width before painting the edge. With the same browser, a padded scan at half white found exactly 111 × 72 pixels at 3× and 74 × 48 at 2×. No tested endpoint drifted or overhung the field in either direction.

The [image check](../../../../../../scripts/check-catalog-slider.py) reads the original PNGs at device resolution. It locates the rail through the screen center below the label, then measures a continuous white run through the thumb on each axis. Light captures use the shadow to separate the cap from the white background. At the upper limit this threshold excludes one antialiased pixel on each side in light mode. The [browser test](../../../../../../site/scripts/test-slider-endpoints.mjs) checks bounding rectangles separately from pixel colors. Its right-to-left cases mirror the endpoints. The SwiftUI captures only cover left-to-right, settled states. The browser hold, edge shading, spring timing and physical touch remain separate comparisons.

## Repeat

From the repository root, recheck the saved PNGs with Python and Pillow. Run the browser check after the [Chromium setup](../../../../../../docs/agent-inspection.md#first-replay).

```sh
python3 scripts/check-catalog-slider.py
node site/scripts/test-slider-endpoints.mjs
```

For new captures follow the [catalog setup](../../../../../../reference/catalog/README.md), then run the commands below. Pass the two printed run folders to `scripts/check-catalog-slider.py` with `--phone` and `--tablet`.

```sh
./scripts/compare-catalog iPhone --interactions --screenshots --test testGlassButton --test testBoundedSlider --test testContextMenu
./scripts/compare-catalog iPad --interactions --screenshots --test testGlassButton --test testBoundedSlider --test testContextMenu
```
