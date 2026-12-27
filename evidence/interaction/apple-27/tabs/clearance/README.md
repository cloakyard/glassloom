# How far the tab rim rises

The [GPUI tab lens](../../../../../crates/glassloom/src/navigation/lens.rs) now gives a steady touch up to 11 pt of clearance on either side and 10 pt above and below the selection. Both the 36 pt and 54 pt slots in the previous [flick recordings](../flick/README.md) gained roughly 20 pt in height. Scaling the full slot by 37% left the shorter one about 7 pt short even before release. Narrower and shorter targets limit the reach proportionally. The mouse profile, explicit `GlassTabLens` sizes and hit targets stay the same.

The sides can now settle while the top and bottom stay raised. The selection height determines how much of the motion stays in the vertical spring. The model blends from the inset 36 pt selection to a 44 pt slot. This is a hypothesis from two geometries. A hold on a different tab keeps its lift longer, while the backing still settles on its own clock. A new contact catches both axes and changing the layout clears the old motion. The [Web dock](../../../../../ports/web/editor-dock.mjs) already separates these springs. Its physics stayed fixed in this comparison.

## Independent simulator run

[Xcode 27.3](captures.json) recorded 29,434 frames in four new portrait movies on iPhone 17 and iPad (A16) simulators running iOS and iPadOS 27.3 (24C64). XCTest ran 148 gestures and 32 binding checks in light and dark appearances with standard contrast, motion and transparency. The Rust models were chosen using the previous movies. The reader marked the native crops independently of model output.

The [height readings](height.json) use release packets 1, 3 and 5 of fast sweeps and 2 and 5 of flicks and holds, counting from zero. Both directions and both appearances contribute. The movie lacked packet 5 of the light iPhone forward fast sweep at 113.67 ms. There are 55 of 56 planned readings, with no replacement. The separate turn study captured 286 of 288 early markers. Dark iPad rightward continuation packet 3 and dark iPhone return home packet 8 were missing.

A visual reading of the upper edge uses an 18 pt strip through the raised rim, checked against the brightness profile reflected around the midpoint of a 96 pt crop. The bottom estimate assumes symmetry. Allow about 1 to 1.5 pt of uncertainty where contours merge. The notes on each crop identify ambiguous edges.

## Rust results

The [replay](gpui/replay.rs) starts each gesture at rest on its recorded selection. It applies the [delivered events](gpui/contacts.txt) to the GPUI motion state, accepts the hit at lift and samples the final optical bounds at 216 release clocks per revision. The [baseline](gpui/b540f97c.txt) and [revised trace](gpui/707317ae.txt) give sample index, center x, width, height, left and top in screen points. The table shows mean absolute error in points.

| Device | Release | Heights | Height before → after | Widths | Width before → after |
| --- | --- | ---: | ---: | ---: | ---: |
| iPad | Hold | 8 | 11.768 → 1.116 | 31 | 11.330 → 2.037 |
| iPad | Fast sweep | 12 | 7.000 → 1.236 | 30 | 5.005 → 4.088 |
| iPad | Flick | 8 | 4.905 → 2.248 | 30 | 3.625 → 2.931 |
| iPhone | Hold | 8 | 3.310 → 1.061 | 34 | 2.621 → 1.470 |
| iPhone | Fast sweep | 11 | 0.962 → 0.962 | 30 | 3.507 → 3.235 |
| iPhone | Flick | 8 | 2.671 → 2.661 | 27 | 4.611 → 3.464 |
| Both | All | 55 | 5.015 → 1.493 | 182 | 5.104 → 2.826 |

Height moved closer on 45 frames and farther away on 10. The clearest regression is the [light iPad forward flick](height/iPad/light/17-release-5.webp). The estimate is 42.5 pt. The old lens was 42.08 pt tall and the new one is 45.49 pt tall. Both iPhone swipe groups changed by less than the measurement uncertainty.

Width improved on 141 fits and worsened on 41. The largest loss was in the light iPhone backward hold at packet 1. The width was 113 pt in the recording, 115.19 pt before and 119.16 pt after. The center trajectory stayed fixed across all 182 fits, with a 3.72 pt mean absolute error. Ten of the height frames lack a horizontal fit. They contribute to the height comparison only.

## Web comparison

WebKit 27.2 on macOS 27.3.1 compared `glassloom-df6855c06e2a0a53` and `glassloom-6f94b6b69df18fb7`. Centers and widths stayed identical across 1,308 matched observations in the [phone turns](iPhone-turns.json), [tablet turns](iPad-turns.json), [phone landings](iPhone-landings.json) and [tablet landings](iPad-landings.json). The continuity filter excluded three light iPad fits at frames 3361, 5991 and 6120 from its screened averages. They are outside the six gestures scored for Rust. The Web mean height error was unchanged at 1.38 pt on iPad and 1.23 pt on iPhone.

## Reproduce

From a prepared checkout, replay the recorded input in two isolated source archives. The script removes its Cargo output on exit. Skip the first Bash command to use the saved traces.

```sh
study=evidence/interaction/apple-27/tabs/clearance
bash "$study/gpui/replay.sh"
mkdir -p target
python3 scripts/review-tab-turns.py "$study"
python3 scripts/review-tab-turns.py "$study" --landings --heights "$study/height.json" \
  --gpui "$study/gpui/b540f97c.txt" "$study/gpui/707317ae.txt" --height-output target/clearance.html
node site/scripts/test-tab-heights.mjs target/clearance.html
```

Select **Rust**, then **Height** or **Width**. Switch between **SwiftUI**, **Previous** and **Current** to move guides over the same recording. An em dash means the horizontal fit is missing. The viewer's width averages use only the marked subset with a horizontal fit. The wider replay above uses all available horizontal fits across the first nine release clocks.

## Checks across controls

Chromium 161, Firefox 162 and WebKit 27.2 each matched 98 tab and 37 other motion checks. Each reproduced 148 selections and 112 callbacks with ordinary and delayed delivery. All [108 rail checks](edges.json) selected once and stayed in range. The [opaque showcase](showcase.json) matched 46 checkpoints in 29 groups per browser.

The [browser reset probes](form-reset.json) compare the switch, media slider and stepper after a native reset, veto, reassignment or interrupted press. Mismatches dropped from 47 of 63 to zero. A separate [shadow root check](form-reset-shadow.json) still failed 9 of 15 times when a mounted control moved into a different root. [Destroying and mounting it again](../../../../../ports/web/README.md#reset-a-form-in-a-shadow-root) passed all 15. The state checks use zero-duration motion and read DOM values after two animation frames.

The [AppKit interruption replay](../../../touch/macos/pending-selection/README.md#split-dividers-and-calendar-days) passed all 42 cases, up from 22. It includes a replaced calendar month and a divider reset before movement. These tests use synthetic input. Simulator and model measurements cannot verify physical touch latency, GPU refraction or platform parity.
