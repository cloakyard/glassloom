# Pinned bars on Mac, iPhone and iPad

On a Mac the soft fade runs a short distance beyond the bar. The iPhone and iPad references show a longer transition with a different tint. The same pinned bar can now use either presentation. Switching presentation leaves the content, safe area, hit targets and scroll offset in place.

## What changed

The [SwiftUI chart](../../../../reference/edge-study/EdgeStudy.swift) keeps four 88 pt columns side by side. From the left, they have no bars, a top bar, a bottom bar and both bars. Each bar contains a large glass button. Compare [Mac](original/mac/light/soft.png), [iPhone](original/iPhone-17/light/soft.png) and [iPad](original/iPad-A16/light/soft.png) at the same scroll position.

Setting an explicit Soft or Hard style together with `scrollEdgeEffectHidden` yielded different results. On macOS 27.3.1 the explicit style stayed visible, including with just one bar. On iOS and iPadOS 27.3 the corresponding edge disappeared. Clearing the explicit style before hiding gave the same bare stripes on all three hosts. This was also true on first display and after restoring the automatic style. See the [second palette run](../../../interaction/scroll-bars/README.md#standard-transparency-on-macos-27) for the effect on the original swatches. Glassloom's single Hidden style already exposes the background.

The touch presentation extends a soft fade up to 36 pt past the bar. Desktop uses 10 pt. Each transition is limited to the available space. Hard keeps the one-pixel divider. Touch uses separate Light and Dark densities for both treatments. We chose the parameters using the original iPhone chart and then ran the taller, inverted chart without changing them.

| Comparison with SwiftUI | Soft, desktop | Soft, touch | Hard, desktop | Hard, touch |
| --- | ---: | ---: | ---: | ---: |
| [Metal at 2× against iPad](metal.json) | 14.437 | 6.919 | 16.310 | 6.889 |
| [Browser canvas at native scale against iPhone and iPad](web.json) | 14.421 | 6.984 | 16.198 | 6.347 |

Each value is the mean absolute difference in grayscale levels out of 255, weighted by sampled rows across both charts and appearances. The Hidden scans matched exactly. All 24 mobile comparisons across Chromium, Firefox and WebKit improved for each visible style. The largest individual Web difference was 123 levels on the [original iPhone Dark chart](original/iPhone-17/dark/hard.png), at y = 827 px in the last column. The bottom transition there begins about 2 pt above the nominal inset. The large button extends past the bar in this case. The exact divider location and the effect of changing button size still need work.

## How we measured

On December 29, 2026, Xcode 27.3 on an M2 Max captured the active Mac window at 2× and the iPhone 17 and iPad A16 simulators at 3× and 2×. The OS builds were 26C91 and 24C64. We kept standard contrast, motion and transparency. Each capture has a matching geometry report. SwiftUI scrolled to the center of item 17 in 36 rows of 20 pt. The 352 × 320 pt viewport stayed fixed across ten style and visibility states, Light and Dark, two charts and three platforms, giving 120 native captures.

The original chart alternates 25% and 75% gray with 56 pt and 44 pt bars. The alternate chart uses 80% and 20% gray with 72 pt and 60 pt bars. The [grader](../../../../scripts/verify-edge-visibility.py) converts the captures to sRGB, validates the frames and averages RGB in the strip from 6 to 10 pt inside each pane. It measures the bar plus 36 pt into the viewport at each pinned edge. Both bars are included in the final pane. All [scan lines](lines.json) keep the original pixel resolution.

The [hidden Metal replay](../../../../reference/edge-study/EdgeReplay.rs) compares 80 frames, including pixel equality between global and local presentation choices. The [browser check](../../../../site/scripts/test-edge-visibility.mjs) samples the canvas before refraction and checks automatic input capability detection against explicit overrides. These stationary strips exclude button faces. They do not measure motion, physical input or display latency.

## Reproduce

Run the archive checks from the root with Pillow, NumPy and the site's Playwright dependencies installed. Pass a built Web module directory as the optional first argument to the browser script to check an extracted preview.

```sh
python3 scripts/verify-edge-visibility.py
node site/scripts/test-edge-visibility.mjs
```

On Apple silicon with screen recording access, XcodeGen, the matching simulators and the prepared Rust workspace, write new frames to empty locations. The capture tool creates and removes its own simulators one at a time. Review the captures before replacing any reference. Use `--write` on the grader to rebuild the two derived JSON files after replacing the reviewed frames.

```sh
out=$(mktemp -d)
python3 scripts/capture-edge-study "$out/original"
python3 scripts/capture-edge-study "$out/alternate" --alternate
python3 scripts/verify-edge-visibility.py --capture "$out/metal"
```
