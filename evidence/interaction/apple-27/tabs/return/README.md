# Where the glass stops after a moving release

After a fast swipe, the tab can be in place while the rim is still moving. In the [previous study](../span/README.md), improving the fit around the label cost a little center accuracy. Looking across earlier recordings showed that the center could lead SwiftUI just after lift and then trail it as the sides closed.

The [shared tab response](../../../../../crates/glassloom/src/navigation/lens.rs) now separates two motions. The initial shift uses the extra glass around the slot. At a moving release near an end, a smaller outward displacement continues while the shoulders close. It follows a squared sine over one lens period and travels no more than 1.75 pt or the configured edge travel, whichever is smaller. A second release starts at the current displacement. A layout change or reduced motion clears it.

The same motion controls the horizontal return and how much widening squeezes the top and bottom. Taller slots can absorb partial compression. The sides close faster after a moving lift. A settled hold or pause unloads a little sooner. All automatic settings depend on the geometry and contact, with the same values in either direction and on both devices. The selection, hit targets, backing response and explicit lens profiles stay independent.

## Fresh SwiftUI recordings

The model was selected from the three preceding studies before examining this comparison. [Xcode 27.3 (27C47)](captures.json) captured 29,608 frames on iPhone 17 and iPad (A16) simulators running iOS and iPadOS 27.3 (24C64) in portrait, light and dark, at standard contrast, motion and transparency. XCTest completed 148 gestures with 32 turn and binding checks and 510 delivered turn movements. Of 719 expected release markers in the turn traces, 712 were visible, including 286 of the first 288. The two early misses were light iPad continue-left index 3 and dark iPad continue-right index 4. Missing samples remain absent.

The [replay](gpui/replay.rs) applies the [delivered contacts](gpui/contacts.txt) and three recorded slot rectangles to the [previous](gpui/21534529.txt) and [current](gpui/d6de902d.txt) GPUI models. Each revision includes 14 gestures × nine release times × two appearances × two devices, or 504 observations. Each row records the index, center x, width, height, left and top in points. These are optical bounds before painting.

## What changed after lift

The [timing comparison](timing.py) groups moving releases separately from holds and paused sweeps. Early samples are strictly before 100 ms after lift. Late samples start at 100 ms. The table uses mean absolute errors in points across both devices and appearances. It retains every automatic horizontal fit.

| Release | Fits | Center before → after | Width before → after |
| --- | ---: | ---: | ---: |
| Moving, early | 147 | 1.220 → 1.169 | 2.274 → 2.237 |
| Moving, late | 101 | **2.908 → 2.141** | **3.783 → 3.060** |
| Rest, early | 92 | 0.738 → 0.738 | 1.647 → 1.629 |
| Rest, late | 80 | 3.545 → 3.490 | 1.730 → 1.724 |
| All | 420 | **1.963 → 1.750** | **2.396 → 2.204** |

Across all fits, the left edge improved from 2.499 to 2.288 pt and the right from 2.264 to 2.085 pt. On moving releases the average signed center error changed from +0.027 to −0.250 pt early and from −0.663 to +0.327 pt late. Positive values mean GPUI led SwiftUI in the direction of travel. The late return now runs a little ahead on average.

### Three misplaced fits

In [light iPad frame 3367](inspect/iPad-light-15-release-6.webp) the glass is around Pins, but the fit jumped 224.25 pt toward Map. The existing continuity check flagged that frame. With that one exclusion, the 419 remaining fits gave center errors of 1.435 → 1.222 pt and widths of 2.393 → 2.203 pt.

In [frame 4883](inspect/iPad-light-23-release-7.webp) and [frame 4884](inspect/iPad-light-23-release-8.webp), also on the light iPad, the glass surrounds Pins. Both fits fall to its left. The continuity check retained them. For a separate sensitivity check after inspection, omitting all three observations from both revisions gives a center error of 1.174 → 0.953 pt over 417 fits. The raw data and the player's default screening remain unchanged.

## Independent visual readings

The reader saw the native crops separately from the model results. The [same plan and method](../span/README.md#independent-measurements) cover both appearances and directions. All 80 preselected frames were readable, including 12 without an automatic fit. The [traced widths](width.json) use the left and right strokes at the central row. The [height marks](height.json) locate the top and bottom edges. Notes identify merging outlines and glare. The 68 paired width readings differed from automatic fits by 1.11 pt on average, so small differences deserve caution.

| Gesture | Frames | Width before → after | Height before → after |
| --- | ---: | ---: | ---: |
| [Paused sweep](pauses.json) | 24 | 1.643 → 1.229 | 1.554 → 1.299 |
| Fast sweep | 24 | 1.673 → 1.496 | 1.171 → 1.171 |
| Flick | 16 | 2.453 → 2.338 | 2.379 → 2.015 |
| Hold | 16 | 1.249 → 1.021 | 0.939 → 0.580 |
| All | 80 | **1.735 → 1.489** | **1.481 → 1.260** |

On these frames width improved in 52 cases and worsened in 27. Height improved in 32 and worsened in 16. The remaining changes were within 0.001 pt. The traced center improved overall from 0.783 to 0.718 pt. For the 12 fast iPad frames it worsened from 0.962 to 1.103 pt. On [iPhone frame 3882](height/iPhone/light/15-release-5.webp) the new rim contracted too soon. The reading was 108.33 × 60 pt. The earlier model gave 107.80 × 59.27 pt and the current one 106.65 × 58.23 pt.

WebKit 27.2 on macOS 27.3.1 returned the same Web tab geometry across 1,359 matched observations on the [iPad turns](iPad-turns.json), [iPhone turns](iPhone-turns.json), [iPad landings](iPad-landings.json) and [iPhone landings](iPhone-landings.json) with `glassloom-bb95361519b2b609` and `glassloom-d6ff3f3e540270cb`. Chromium, Firefox and WebKit each replayed 148 selections with 112 callbacks under both ordinary and delayed delivery.

## Reproduce the comparison

From a prepared checkout, the first command after setting the path rebuilds both Rust revisions with the same probe. It checks both traces and cleans up the temporary directory. The other checks use the saved files.

```sh
study=evidence/interaction/apple-27/tabs/return
bash "$study/gpui/replay.sh"
python3 "$study/timing.py"
mkdir -p target
python3 scripts/review-tab-turns.py "$study"
python3 scripts/review-tab-turns.py "$study" --landings \
  --heights "$study/height.json" --widths "$study/width.json" \
  --gpui "$study/gpui/21534529.txt" "$study/gpui/d6de902d.txt" \
  --height-output target/return.html
node site/scripts/test-tab-heights.mjs target/return.html
```

Choose **Rust** in the marked frame review. Switch between **Automatic** and **Traced** under **Width**. The [full landing player](../../../../../docs/integration.md#compare-tab-motion-on-mac) also needs the matching recording crops. Use `#rust-motion` to open the forward flick with current rim guides. Choose **Play from start** at 1× to follow the recorded input timing. At ⅛×, compare the two edges frame by frame. Slow displays can skip intermediate frames during playback. The arrows step through individual matched samples.

## Related checks

- [Sheet and refresh probes](../../../touch/macos/pending-selection/README.md#sheet-handles-and-pull-to-refresh) improved from 6/40 to 40/40 direct cases and 29/33 to 33/33 mouse cases on macOS 27.3.1. The handle now previews height through a drag and commits only at lift. A nested row can keep a tap or horizontal swipe while its parent handles a downward pull. These were synthetic AppKit and GPUI inputs.
- [Overlapping WebGL lenses](../../../../web/webgl/cached-redraw.md) now use a reusable tile during direct full-canvas composition. All 450 mixed reference frames matched byte for byte with Chromium and SwiftShader. The extra storage and draws are recorded separately in the [consumer results](../../../../web/consumer.json).
- The simulator spring checks compared 2,480 samples on each runtime. Rust's worst position error was below 0.000001 pt. Physical touch, display timing and the rendered result on Metal or a physical WebGL GPU remain unverified in this study.
