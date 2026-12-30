# Menu text and edges on fifteen backgrounds

The menu now places its captions and shortcuts half a point lower on a 2× display, draws a fuller disclosure arrow and separates disabled text from dividers. A one-pixel contour follows the panel shadow. The panel layout, selection bounds and pointer targets stay in place. The [submenu comparison](../visibility/README.md) covers the separate case where a highlighted row meets a second panel.

On macOS 27.3.1 (26C91) the open menu was closer to SwiftUI on every background in light and dark appearances. The largest improvement came at the outside edge. The blank glass sample stayed identical. The panel still differs from SwiftUI, especially over saturated colors.

## What changed

Each cell gives mean absolute error in recorded RGB codes per channel, from 0 to 255. Lower is better. The table includes all 16 stops in sequence, with black repeated to check for stale frames. All six runs returned to the exact initial crop.

| Fixed region | Light before → after | Dark before → after |
| --- | ---: | ---: |
| Panel interior including commands | 10.91 → 9.84 | 9.63 → 9.01 |
| Depth caption | 15.92 → 11.94 | 14.30 → 12.83 |
| Disabled Currents caption | 9.67 → 8.51 | 9.49 → 7.50 |
| Style disclosure arrow | 10.99 → 9.55 | 9.53 → 8.33 |
| Divider | 11.07 → 8.66 | 6.80 → 5.81 |
| Outside left edge | 47.34 → 9.55 | 65.00 → 21.74 |
| Blank glass | 9.22 → 9.22 | 7.20 → 7.20 |

There were local regressions. Two light disabled captions had up to 0.10 more error. Four divider samples in each appearance got worse, by up to 4.01 in light mode and 2.00 in dark mode. Enabled text keeps its full foreground contrast. The remaining optical work includes textured and moving backgrounds and screen-scale checks on other platforms.

## Recheck the captures

Run `python3 evidence/verification/menu-native/palette/verify.py` with NumPy and Pillow. The [verifier](verify.py) uses the same rectangles for both apps. It checks that the whole interior, Depth caption and arrow each improve at every stop. It also checks aggregate improvements separately for the nine grays and primaries and the six mixed colors. The repeated black sample does not enter either group.

The [run records](runs.json) contain the original events, profiles by digest, bare background readings for each closed and open frame, and crop digests. Six PNG strips store unconverted RGB codes from the same display, without screen metadata. Each tile is 346 × 360 pixels at (170, 195) in the window capture. The native window is 1280 × 680 pixels and the Glassloom window includes two extra bottom scan lines. Neither crop was rescaled.

The [recorder](../../../../reference/interaction/MenuReplay.swift) now converts the requested sRGB color into the bitmap color space before checking the bare host. For example, red measured (234, 51, 35) on this display. Comparing to (255, 0, 0) incorrectly rejected it as stale. The tolerance remains one code per channel. The recorder also preserves the window scale when AppKit adds a menu window to the capture group on macOS 27.

## Repeat on the measurement display

Build a baseline probe from `2de405779` with the corrected recorder, then build the current probe and the native reference. Use standard contrast, transparency and motion, with Keyboard Navigation off. Set `BEFORE` and `AFTER` to the two absolute probe paths. Run the following from the repository root with the test windows unobstructed.

```bash
set -eu
out=$(mktemp -d)
xcrun swiftc reference/interaction/{ControlRecording,MenuReplay,MenuReference}.swift \
  -target "$(uname -m)-apple-macos26.0" -o "$out/reference"
export GLASS_MENU_SUBMENUS=1 GLASS_MENU_TONES=1
for theme in light dark; do
  mkdir -p "$out"/{native,before,after}/tones/"$theme"
  "$out/reference" "$out/native/tones/$theme" "$theme"
  "$BEFORE" --capture-menu "$out/before/tones/$theme" "$theme"
  "$AFTER" --capture-menu "$out/after/tones/$theme" "$theme"
done
python3 evidence/verification/menu-native/palette/verify.py --capture "$out"
```

The saved host readings are specific to this display. A different profile needs a new reference sweep and an independent review of the expected device values.
