# Catching a flick at the end of the tab bar

The same moving lens can widen on approach and start regaining height before the width settles. The Web dock and GPUI now use the motion remaining at lift to drive this response. A finger that pauses before lifting leaves less motion in the rim. Neither implementation moves the hit targets.

## Same recordings, two implementations

Xcode 27.3 recorded [four new movies](captures.json) in light and dark appearances on portrait iPhone 17 and iPad (A16) simulators running iOS and iPadOS 27.3 (24C64). Contrast, motion and transparency were standard. XCTest completed 148 gestures and 32 selection checks. There were 29,843 movie frames. The recordings contained 287 of 288 early turn release markers. The missing marker was packet 3 of the dark iPad rightward continuation.

The [previous recordings](../vertical/README.md) informed the Web changes. Both new device recordings were reserved for Web validation. The GPUI prototype used the earlier recordings for development. Some of the new iPad Web results were already visible during that work, so treat the GPUI results as a replay against the same examples.

The [56 height estimates](height.json) were read from native crops before inspecting the corresponding Web measurements. Both directions and both appearances used release packets 1, 3 and 5 for fast sweeps, and 2 and 5 for flicks and holds, counting from zero. All planned frames were available. The estimate folds the top and bottom brightness profiles around the middle of a 96 pt crop over an 18 pt strip. It assumes vertical symmetry. Allow roughly 1 to 1.5 pt of uncertainty where the contours overlap. Nine frames have no reliable horizontal fit. They remain in the height results.

### Mean absolute height error in points

| Simulator | Release | Frames | Web previous → current | GPUI previous → current |
| --- | --- | ---: | ---: | ---: |
| iPhone | Flick | 8 | 4.72 → 2.32 | 8.21 → 3.10 |
| iPhone | Fast sweep | 12 | 1.39 → 1.08 | 4.17 → 1.31 |
| iPhone | Hold | 8 | 0.84 → 0.84 | 4.06 → 4.06 |
| iPad | Flick | 8 | 3.06 → 2.11 | 9.07 → 4.75 |
| iPad | Fast sweep | 12 | 1.25 → 1.25 | 9.83 → 7.60 |
| iPad | Hold | 8 | 0.59 → 0.59 | 11.43 → 11.43 |

All eight iPhone flicks moved closer to the native estimate in WebKit. Seven of the 12 fast iPhone samples moved farther away despite the lower mean. In the [light forward sweep](height/iPhone/light/23-release-1.webp) at 41 ms the native estimate is 63 pt. The previous Web height was 63.32 pt and the new one is 61.68 pt.

Three iPad flick samples got worse on Web. In the [dark backward flick](height/iPad/dark/18-release-5.webp) at 112 ms the estimate is 49.5 pt and the two Web readings are 47.91 and 44.93 pt. GPUI remains too short on iPad. Its default 37% vertical expansion of a 36 pt slot reaches only 49.32 pt at full lift before compression. The short hold response is another source of error.

### GPUI width error in points

The [Rust replay](gpui/replay.rs) feeds the original target rectangles and [delivered contacts](gpui/contacts.txt) into the private tab motion state. Each gesture starts at rest with the recorded selection. The probe accepts the hit on lift and samples the optical bounds at the first nine release clocks. It compares [cdd96e24](gpui/cdd96e24.txt) and [93981487](gpui/93981487.txt) at 216 clocks each. Measurements below use every available horizontal fit in these gestures. The row format is sample index, center x, width, height, left and top in screen points after the REPLAY tag.

| Simulator | Release | Fits | Previous → current |
| --- | --- | ---: | ---: |
| iPhone | Flick | 29 | 7.40 → 4.18 |
| iPhone | Fast sweep | 26 | 13.76 → 2.74 |
| iPhone | Hold | 31 | 3.60 → 3.60 |
| iPad | Flick | 30 | 8.79 → 3.73 |
| iPad | Fast sweep | 31 | 14.50 → 5.84 |
| iPad | Hold | 32 | 11.25 → 11.25 |

The [GPUI lens](../../../../../crates/glassloom/src/navigation/lens.rs) uses one lift spring and a separate backing. The [Web dock](../../../../../ports/web/editor-dock.mjs) can vary the horizontal and vertical periods independently. Both estimate how far the lens could travel within one follower time constant, use the remaining space to determine the edge response and bound widening by the configured sweep. Changing layout discards the old GPUI pulse. A re-grip on the same layout can catch it. The release keeps its original period if the next touch changes the timing.

WebKit 27.2 on macOS 27.3.1 compared `glassloom-5275d3ec3afd4e65` with `glassloom-df6855c06e2a0a53`. Center and width stayed identical across the 1,359 matched observations in [iPhone turns](iPhone-turns.json), [iPad turns](iPad-turns.json), [iPhone landings](iPhone-landings.json) and [iPad landings](iPad-landings.json). Two light iPad sweep fits at frames 3430 and 3432 were screened out of the continuity averages. They fall outside the six gestures in the GPUI replay.

## Inspect and reproduce

From a prepared checkout, run the commands below. The first command builds each Rust revision in a temporary archive and removes its Cargo output on exit. The remaining commands use the checked-in files.

```sh
study=evidence/interaction/apple-27/tabs/flick
bash "$study/gpui/replay.sh"
mkdir -p target
python3 scripts/review-tab-turns.py "$study"
python3 scripts/review-tab-turns.py "$study" --landings --heights "$study/height.json" \
  --gpui "$study/gpui/cdd96e24.txt" "$study/gpui/93981487.txt" --height-output target/flick.html
node site/scripts/test-tab-heights.mjs target/flick.html
```

Select a frame and switch between **Web** and **Rust**. Choose **Previous** or **Current** to see the model edges on the original simulator frame. These guides compare browser layout and pre-paint Rust geometry to a simulator movie. They cannot establish hardware touch latency or optical refraction.

## Checks across controls

Chromium 161, Firefox 162 and WebKit 27.2 each passed all 98 tab clock cases, up from 78. Each reproduced 148 selections and 112 callbacks with ordinary and delayed delivery. All [108 rail checks](edges.json) stayed in range. The [opaque showcase](showcase.json) matched 46 checkpoints in 29 groups per browser.

The [range and media slider probes](slider-reset.json) include resets during release, cancellation and keyboard handoff. Mismatches fell from 48 of 90 to zero. Six additional Chromium touch cases also passed. The [AppKit action probes](../../../touch/macos/pending-selection/README.md) cover button, toggle, checkbox and stepper interruptions on both the visible face and expanded targets. These use synthetic input on macOS.
