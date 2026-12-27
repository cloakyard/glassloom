# How the tab rim settles after a pause

On the iPad, lifting a finger after a slow drag made the Rust rim shrink while the SwiftUI glass was still raised. At the [first marked release](height/iPad/light/15-release-1.webp), 58.8 ms after lift, the native width was about 82.5 pt. The [previous model](gpui/84f6b323.txt) gave 75.0 pt. The [revised model](gpui/d4402e05.txt) gave 84.8 pt.

The [shared tab lens](../../../../../crates/glassloom/src/navigation/lens.rs) now uses the held response when a touch settles at the end of a drag. As the swipe speeds up, it blends toward the moving release. A fast crossing of unequal labels carries the previous width longer. Repeated movements at the same target width leave the transition running. At partial compression the sides can return earlier. The time scales depend on the motion period, speed and slot height. The backing still has its own shorter return. The change preserves explicit lens sizing, mouse input and reduced motion.

## Independent measurements

The motion change was selected on earlier recordings before examining these new measurements. [Xcode 27.3](captures.json) recorded 29,755 frames across four portrait runs on iPhone 17 and iPad (A16) simulators with iOS and iPadOS 27.3 (24C64). XCTest completed 148 gestures and 32 binding checks across both appearances with standard contrast, transparency and motion. The direction changes had all 288 early markers and 726 of 727 overall. A late marker in the light iPad continue-left turn was absent.

The [eight paused drags](pauses.json) crossed from one end tab to the other at a requested 140 pt/s. The request included 400 ms at rest before lift. The recorded pause was 399.4–400.0 ms at the source and 407.3–412.2 ms between delivered events.

Before comparing the models, we selected release packets 1, 3 and 5 for paused and fast sweeps and 2 and 5 for flicks and adjacent holds, counting from zero. Both directions and both appearances on each device gave 80 crops. The reader had only the SwiftUI crops. All 80 were readable, including 12 without an automatic fit.

- [Width readings](width.json) record the left and right strokes in crop pixels and their midpoint and separation in points. The guide uses the original edges and row. A four-point horizontal band and the curved shoulders helped distinguish the rim from the plate.
- [Height readings](height.json) record the central top and bottom strokes. An 18-point-wide brightness profile and the shoulders helped identify the boundary as the fill took over. Heights are rounded to hundredths of a point.
- The iPhone used three pixels per point and the iPad two. These are visual estimates. Refraction, low contrast, overlap and video compression limit precision. Each reading includes a note. The review checks the frame and SHA-256 of each crop before displaying a traced width.

### Mean absolute error against the traced frames, in points

| Gesture | Frames | Width before → after | Height before → after | Center before → after |
| --- | ---: | ---: | ---: | ---: |
| Paused sweep | 24 | 6.25 → 2.06 | 6.31 → 1.32 | 1.25 → 0.60 |
| Fast sweep | 24 | 2.64 → 2.06 | 1.64 → 1.64 | 2.13 → 2.14 |
| Flick | 16 | 1.59 → 1.50 | 1.86 → 1.86 | 1.14 → 1.14 |
| Hold | 16 | 1.78 → 1.78 | 1.49 → 1.49 | 0.35 → 0.35 |
| All | 80 | **3.34 → 1.90** | **3.06 → 1.56** | **1.31 → 1.12** |

The largest change was on the iPad. In its 12 paused frames, width error fell from 10.08 to 2.02 pt and height error from 9.43 to 1.62 pt. On the iPhone the same measures fell from 2.42 to 2.10 pt and from 3.19 to 1.03 pt.

Across all 80 frames width was closer in 40 and farther away in 12. Height was closer in 23 and farther away in one. The rest changed by at most 0.001 pt. In [iPhone frame 3910](height/iPhone/light/15-release-3.webp), the earlier bounds of 107.41 × 58.92 pt were closer to the estimated 108 × 60 pt than the new 112.80 × 63.81 pt. The new rim stays raised too long there.

## Automatic horizontal fits

The [replay](gpui/replay.rs) feeds the same [delivered touch packets](gpui/contacts.txt) and initial slot geometry through each Rust revision. It accepts the requested selection at lift. Fourteen gestures × nine release clocks × two devices × two appearances give 504 samples per revision. A row reports index, center x, width, height, left and top in screen points. These are GPUI bounds before painting. Physical touch, display latency and Metal rendering still need separate checks.

There were 422 usable horizontal fits across the full set. The 68 shared with the traced subset differed from the visual widths by 1.24 pt on average. Neither method fills gaps in the other. All raw fits, including the flagged observation, contribute to this table.

| Mean absolute error in points | iPhone, 213 fits | iPad, 209 fits | Both, 422 fits |
| --- | ---: | ---: | ---: |
| Width | 2.508 → 2.185 | 4.182 → 2.783 | **3.337 → 2.481** |
| Center | 0.968 → 0.963 | 1.953 → 1.978 | **1.456 → 1.466** |

Across both devices the left edge improved from 2.411 to 2.064 pt and the right edge from 2.152 to 1.778 pt. Center error increased slightly. Medium iPad sweeps also lost width accuracy, from 1.799 to 2.000 pt across 33 fits.

The existing continuity check flagged [iPad frame 5016](inspect/23-release-7.webp). The lens is around Pins, but the fitted center jumped 113 pt back toward Destinations. With this one fit omitted from both revisions, width error was 3.136 → 2.280 pt and center error was 1.199 → 1.210 pt. The flagged result remains in the raw data.

## Replay and review

From a prepared checkout, the first command below the study path verifies both Rust revisions in a temporary build directory and removes it on exit. The rest use the saved receipts and crops.

```sh
study=evidence/interaction/apple-27/tabs/span
bash "$study/gpui/replay.sh"
mkdir -p target
python3 scripts/review-tab-turns.py "$study"
python3 scripts/review-tab-turns.py "$study" --landings \
  --heights "$study/height.json" --widths "$study/width.json" \
  --gpui "$study/gpui/84f6b323.txt" "$study/gpui/d4402e05.txt" \
  --height-output target/span.html
node site/scripts/test-tab-heights.mjs target/span.html
```

Open the review with `#rust-width` to start on the traced paused sweep. Switch between **Traced** and **Automatic** while keeping the same frame. Click **Previous** or **Current** to move the guide. [Review instructions](../../../../../docs/integration.md#compare-tab-motion-on-mac) also cover exporting the full recording when the movie crops are available.

## Checks across controls

WebKit 27.2 on macOS 27.3.1 returned the same tab geometry for `glassloom-266e191d482a1f40` and `glassloom-bb95361519b2b609` across 1,354 matched observations in the [iPhone turns](iPhone-turns.json), [iPad turns](iPad-turns.json), [iPhone landings](iPhone-landings.json) and [iPad landings](iPad-landings.json). Chromium, Firefox and WebKit each reproduced 148 selections and 112 callbacks with ordinary and delayed delivery. Both simulator spring runs delivered 2,480 samples. Rust's largest position difference from SwiftUI was below 0.000001 pt. Matching the spring alone does not establish visual parity.

- [Drag ownership](drag-ownership.json) now agrees across 96 separate and batched paths. Earlier batches triggered 24 extra reorder requests, 12 selections and nine refreshes. These checks use constructed events, with separate Chromium touch emulation.
- The [opaque showcase](showcase.json) passed 29 groups per browser. All 108 [tab edge checks](edges.json) kept the selection inside the rail. An [intermittent WebGL failure](../../../../web/webgl/cached-redraw.md#reference-frame-62-recurred) remains open.
- [Mac swipe rows, sheets and popovers](../../../touch/macos/pending-selection/README.md#swipe-rows-sheets-and-popovers) passed 39 of 39 synthetic direct-input cases, up from 16. All 13 mouse cases still passed.
