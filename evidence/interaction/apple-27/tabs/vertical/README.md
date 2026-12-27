# Lens height after lift

On a fast sweep the old Web lens flattened while the SwiftUI rim was still raised. The [earlier study](../settling/README.md) showed this on each of four iPad frames. On new recordings the mean absolute height error fell from 7.30 to 1.23 pt for the 12 sampled frames from fast iPad sweeps. The iPhone result is mixed. Its mean improved, but seven of 12 individual fast sweep frames moved farther from the native estimate.

## One response across layouts

The [dock](../../../../../ports/web/editor-dock.mjs) lets the top and bottom finish their return even when horizontal momentum shortens the release along the bar. Both axes use the same press curve. A second touch catches the ongoing return. An explicit release period still governs both axes.

The [optical layer](../../../../../ports/web/dock-lens.mjs) trades the fractional widening of a free pulse for the same fractional loss of height. That keeps the area approximately constant for small strains. The stronger compression under a moving finger still applies to the portion stretched by the grip. The adjustment uses the spring periods and strain, with no new device or gesture thresholds. This is a model of the observed motion. It does not identify Apple's underlying implementation.

## Independent measurements

Xcode 27.3 recorded [four new movies](captures.json) in portrait on the iPhone 17 and iPad (A16) simulators running iOS and iPadOS 27.3 (24C64). Both light and dark appearances used standard contrast, transparency and motion. XCTest passed all 148 gestures and 32 selection checks. The 29,697 movie frames contained 285 of 288 requested early turn release markers. The two simulator runs also returned the same 2,480 reference spring samples. Against those samples the largest Rust position difference was under 0.000001 pt.

The [56 marked frames](height.json) were chosen by gesture and release packet before reading the new Web heights. For both directions, appearances and devices, the plan included packets 1, 3 and 5 after each fast sweep and 2 and 5 after each flick and hold, counting from zero. Every requested frame was available. WebKit 27.2 on macOS 27.3.1 replayed the same delivered contacts with `glassloom-9ac4c0024e8f98ee` and `glassloom-5275d3ec3afd4e65`.

The table gives mean absolute height error in points. Each frame has equal weight. The last two columns count the frames that moved closer to or farther from the SwiftUI estimate.

| Simulator | Release | Frames | Previous | Current | Closer | Farther |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| iPad | Fast sweep | 12 | 7.30 | 1.23 | 12 | 0 |
| iPad | Flick | 8 | 4.86 | 2.27 | 6 | 2 |
| iPad | Hold | 8 | 0.90 | 0.90 | 0 | 0 |
| iPhone | Fast sweep | 12 | 2.62 | 1.62 | 5 | 7 |
| iPhone | Flick | 8 | 4.66 | 3.80 | 8 | 0 |
| iPhone | Hold | 8 | 1.77 | 1.77 | 0 | 0 |

- The largest setback is the [dark iPhone forward sweep](height/iPhone/dark/23-release-1.webp) at 42.53 ms. The native estimate is 60 pt. The previous lens was 59.78 pt tall and the new one reaches 63.22 pt. The middle sample of each fast phone sweep improved.
- Two dark iPad flicks still sit too high near 115 ms. Both the [forward](height/iPad/dark/17-release-5.webp) and [backward](height/iPad/dark/18-release-5.webp) frames measure about 43 pt. The model moved from about 39.1 to 47.6 pt.
- All eight iPhone flicks remain short, by an average of 3.80 pt. A general reduction in release height would make those errors worse.

### How to read the marks

The native estimate uses the projecting shoulders and the average brightness over a strip 18 pt wide at the marked column. The top and bottom brightness profiles were folded around the middle of the 96 pt crop. The resulting marks assume vertical symmetry. They measure height and cannot detect a vertical shift. Where the outer rim disappears, the observation notes identify the visible inset edge or fill.

Allow roughly 1 to 1.5 pt of visual uncertainty. As a sensitivity check, vary each native estimate independently by up to 1.5 pt. For each frame, subtract the current absolute error from the previous absolute error at both endpoints and keep the smaller difference. The mean of these lower bounds is +4.07 pt for fast iPad sweeps and +0.15 pt for fast iPhone sweeps. The lower bound for iPad flicks is −0.40 pt, so that improvement is less certain. This calculation describes sensitivity to the chosen tolerance, without assigning probabilities to the measurements.

The file paths are relative to `height/`. The column and edge rows are source pixels. Divide the difference between bottom and top by display scale to recover the height in points. The Web bounds are left, top, width and height in points relative to the crop. The viewer checks the movie frame, elapsed time, scale and horizontal bounds. Exporting with freshly extracted crops also checks their bytes. A horizontal fit was available on 44 frames. The other 12 remain in the height table, including both late iPad flicks.

## Horizontal motion and input

Center and width were identical across Web builds on all 1,345 matched observations. The [iPad turns](iPad-turns.json) and [iPhone turns](iPhone-turns.json) include 842 press, movement and release observations. The [iPad landings](iPad-landings.json) and [iPhone landings](iPhone-landings.json) include 503. The existing continuity check omits iPad frames 3465, 3466, 3724 and 6114 from its screened averages. Another suspect iPad fit at frame 5012 stays in those averages. Both the full and screened results are available in the player.

Chromium 161, Firefox 162 and WebKit 27.2 each reproduced 148 selections and 112 change callbacks with ordinary and delayed event delivery. Each passed all 82 [tab clock checks](../../../../../site/scripts/test-tab-clock.mjs), up from 66. All [108 rail trials](edges.json) stayed within bounds. The [opaque showcase](showcase.json) reproduced all 46 checkpoints across 29 groups per engine.

The [stepper tests](functional.json) compared separate and batched movements across a seam or outside the original half. Divergent outcomes fell from 39 of 60 to zero. The repeat indicator remained armed outside the control in 30 of 48 pending scroll contacts before the change and zero afterward. These are constructed browser events. The [separate AppKit tests](../../../touch/macos/pending-selection/README.md) cover slider edit callbacks and interruptions before a drag begins.

### Reproduce the review

Run from the repository root with the Python imaging dependencies and the site's Playwright browsers installed.

```sh
study=evidence/interaction/apple-27/tabs/vertical
mkdir -p target
python3 scripts/review-tab-turns.py "$study"
python3 scripts/review-tab-turns.py "$study" --landings --heights "$study/height.json" \
  --height-output target/heights.html
node site/scripts/test-tab-heights.mjs target/heights.html
```

The checked-in crops support all 56 height comparisons. The [full player instructions](../../../../../docs/integration.md) cover fresh recordings and the horizontal review. These results compare controlled browser geometry to simulator pixels. Physical touch latency, frame presentation and optical refraction remain unverified.
