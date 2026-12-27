# Stationary SwiftUI label contrast

**On iOS and iPadOS 27.3 the default label followed the appearance across all 11 backgrounds.** At the center of the text strokes, automatic and explicit primary both measured black in light appearance and white in dark appearance. This observation covers a SwiftUI `Text` with `glassEffect`. A toolbar, button style or other container may behave differently.

### Design reference

| Simulator | Samples | Automatic below 4.5∶1 on Clear | Automatic below 4.5∶1 on Regular |
| --- | --- | ---: | ---: |
| iPhone 17, iOS 27.3 (24C64), 3× | [Pixels](phone.webp) · [Measurements](phone.csv) | 13/26 | 9/26 |
| iPad A16, iPadOS 27.3 (24C64), 2× | [Pixels](pad.webp) · [Measurements](pad.csv) | 13/26 | 9/26 |

Each count covers nine uniform backgrounds and four halves from two split backgrounds, in light and dark appearances. The ratios below use the observed ink and glass, including the effect of the material on the backdrop.

| Backdrop and appearance | Clear plate | Regular plate | Automatic ink | Clear contrast | Regular contrast |
| --- | --- | --- | --- | ---: | ---: |
| Black in light | `#202020` | `#858585` | `#000000` | 1.29 | 5.69 |
| White in dark | `#FFFFFF` | `#B9B9B9` | `#FFFFFF` | 1.00 | 1.96 |
| `#757575` in dark | `#909090` | `#7F7F7F` | `#FFFFFF` | 3.19 | 4.00 |
| `#767676` in dark | `#919191` | `#808080` | `#FFFFFF` | 3.15 | 3.95 |

The split fields put the boundary through the middle of the word. On Clear, a single black label gave 1.29∶1 on the black half and 21∶1 on the white half. A white label gave 16.29∶1 and 1∶1. A single choice based on the mean backdrop can therefore leave part of the word unreadable.

### Earlier OS compatibility

The [iPhone 17 iOS 26.2 (23C54) capture](compatibility.webp) used the same code and SDK. On Regular, automatic and primary switched to light ink (`#F3F3F3`) over black in light appearance, with a `#131313` plate and 16.75∶1 contrast. Over white in dark appearance they switched to black on a `#FDFDFD` plate, yielding 20.65∶1. Clear kept dark ink in the first case and white ink in the second. The [measurements](compatibility.csv) contain two Regular samples and 13 Clear samples below 4.5∶1. The two low Regular measurements occurred on split backgrounds. These observations establish no transition threshold.

### Method and limits

The [SwiftUI app](../../../../reference/luminance/Luminance.swift) ran on disposable simulators from Xcode 27.3 (27C47) on macOS 27.3.1. Each static launch placed untinted 160 × 48 pt capsules 192 pt apart over an sRGB field. The word “Glass” used 17 pt semibold system text. Each row had an independent effect. Reduce Motion, Reduce Transparency and increased contrast were off. No input or animation was injected. The 27.3 iPhone values `#757575` and `#767676` came from a second identical simulator configuration.

The lossless sheets store the original 60 × 24 pt centers at native scale. Each column shows one appearance and material pair in order from light Clear through light Regular, dark Clear and dark Regular. Each field starts with one point of exposed backdrop, then empty glass, automatic text, primary, white and black. Field order follows the CSV. The [reader](../../../../scripts/check-apple-luminance-pixels.py) selects pixels where all channels are at least 248 with white text and at most 7 with black text. It checks the plate against the four text rows outside the glyphs and samples the same coordinates under every treatment.

Ratios compare per-channel median ink and empty plate colors using linearized sRGB relative luminance. They describe representative glyph interiors. They do not establish worst-pixel contrast or accessibility conformance. Hardware displays, moving scenes, increased contrast, translucent overlays and interaction remain unverified here.

### Repeat

With Python, NumPy and Pillow with WebP support, regrade the saved pixels from the repository root.

```sh
python3 scripts/check-apple-luminance-pixels.py
```

To refresh the measurements on a Mac with the simulator runtimes installed, use new directories and run one simulator at a time. The final commands replace the corresponding recorded sample sheets and CSV files.

```sh
python3 scripts/check-apple-luminance.py iPhone-17 target/apple-luma/phone
python3 scripts/check-apple-luminance.py iPad-A16 target/apple-luma/pad
python3 scripts/check-apple-luminance.py iPhone-17 target/apple-luma/compatibility --runtime 26.2
for device in phone pad compatibility
do
  python3 scripts/check-apple-luminance-pixels.py --record "$device" --source "target/apple-luma/$device"
done
```
