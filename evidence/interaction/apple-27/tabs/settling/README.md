# How the tab rim settles

A stationary hold and a flick to the end of the bar can leave the same destination selected. The two lenses settle differently. In the [Web dock](../../../../../ports/web/editor-dock.mjs) the ratio between the press and switch frequencies now controls how long the lens stays raised after a hold. A moving release transfers some of its remaining speed into a brief lean and a change of width. The plate can compress underneath the lens. Neither the lean nor the width pulse moves the hit target.

Both layouts use the same calculation. The [browser tests](../../../../../site/scripts/test-tab-clock.mjs) exchange the two switch periods, reverse the physical direction, change the label widths and catch the moving rim. The response follows the configured timing. An explicit release period still fixes the duration. The test also checks that an interior lift with no visible pulse leaves the next flick free to stretch.

## Independent recordings

The [previous recordings](../shoulders/README.md) informed the change. Xcode 27.3 recorded a [new set](captures.json) on disposable iPhone 17 and iPad (A16) simulators running iOS and iPadOS 27.3 (24C64) in portrait, at 3× and 2× respectively. Both appearances used standard motion, transparency and contrast. XCTest completed 148 gestures and 32 turn selection checks. The movies contained 29,414 frames and showed 286 of the 288 requested early turn release markers. A visible marker still needs a readable rim and two matching Web measurements to enter a comparison.

WebKit 27.2 on macOS 27.3.1 replayed the contacts on the earlier build `glassloom-dddb4d5510cc0a04` and revised build `glassloom-9ac4c0024e8f98ee`. Each entry gives mean absolute error in points against the same native frames after lift. The continuity check uses only recorded SwiftUI positions. Delayed delivery holds the Web press and lift handlers up to 80 ms. Its denominator counts matched on-time frames.

| Release | Matched | Center, previous → current | Width, previous → current |
| --- | ---: | ---: | ---: |
| [iPad sweeps](iPad-landings.json) | 152 / 180 | 2.145 → 1.445 | 3.576 → 2.704 |
| iPad holds | 55 / 72 | 0.570 → 0.570 | 7.174 → 2.053 |
| [iPad turns and continuations](iPad-turns.json) | 129 / 144 | 3.108 → 2.927 | 3.870 → 3.870 |
| iPad delayed turns | 72 / 129 | 4.072 → 3.879 | 3.914 → 3.914 |
| [iPhone sweeps](iPhone-landings.json) | 153 / 180 | 2.190 → 1.409 | 3.922 → 2.914 |
| iPhone holds | 59 / 72 | 0.412 → 0.412 | 1.780 → 1.780 |
| [iPhone turns and continuations](iPhone-turns.json) | 122 / 144 | 1.492 → 1.707 | 5.542 → 3.719 |
| iPhone delayed turns | 65 / 122 | 1.102 → 1.290 | 3.530 → 3.868 |

The center of the iPad Destinations → Pins → Map reversal improved from 1.750 to 1.410 pt of error. The fastest forward sweep improved from 2.154 to 2.037 pt. Pins → Map → Pins regressed from 9.053 to 9.224 pt including the bad fit described below. On iPhone the fastest forward and backward sweeps regressed from 2.198 to 2.478 pt and 1.001 to 1.541 pt. Press and drag averages stayed unchanged.

### Checking the two edges

The [review player](../../../../../docs/integration.md#compare-tab-motion-on-mac) can overlay a fitted pair of edges directly on a frame. Left and right follow screen coordinates throughout a reversal. For each sample subtract or add half the width to the center and compare that edge against SwiftUI. Average the absolute differences only after doing this calculation on each frame.

| Release | Left edge, previous → current | Right edge, previous → current |
| --- | ---: | ---: |
| iPad sweeps | 2.609 → 1.773 | 2.765 → 1.982 |
| iPad turns and continuations | 4.140 → 4.009 | 3.109 → 2.834 |
| iPhone sweeps | 2.829 → 1.964 | 2.894 → 1.943 |
| iPhone turns and continuations | 3.142 → 2.296 | 2.986 → 2.374 |

Both iPhone edges improved on average during turns even though the center was less accurate. The width improvement was large enough to bring each side closer to the observed rim. Delayed iPhone turns still need work on both center and width.

### Fading outlines

Four iPad light frames place a fitted edge over text while the selection remains at Pins. The pre-existing continuity check excluded sweep frame 3381 and turn frame 6007. With both restored, the raw sweep error is 2.907 → 2.212 pt for center and 4.174 → 3.249 pt for width across 153 frames. The raw turn error is 3.926 → 3.753 pt and 4.510 → 4.510 pt across 130 frames.

Frames 5876 and 6010 **remain in the main scores**. The player now highlights consecutive suspect fits against the last unflagged center and leaves the recovery frame unmarked. As a sensitivity check, removing those two extra observations would give 1.703 → 1.516 pt of center error and 3.079 pt of width error across 127 iPad turns. No iPhone frame was excluded by the continuity check.

### A separate height check

The [14 marked crops](height.json) sample a hold and fast sweep releases on both devices. The native height estimates were recorded before reading the matching Web heights. Follow the two shoulders toward the middle of the lens, then compare brightness changes above and below the center over an 18 pt strip. Where the outline fades into the plate, the inset fill can supply the only visible edge. Allow about 1 pt of uncertainty, rising to 1.5 pt where the contours overlap. These are visual estimates on a small subset. They have no weight in the horizontal scores.

| Release | Frames | Mean absolute height error in points, previous → current |
| --- | ---: | ---: |
| iPad holds | 3 | 5.67 → 0.42 |
| iPad fast sweeps | 4 | 7.45 → 7.45 |
| iPhone holds | 4 | 1.69 → 1.69 |
| iPhone fast sweeps | 3 | 4.37 → 2.84 |

The revised hold falls within the visual uncertainty of the three marked iPad frames. All four fast iPad releases still flatten too early. For example, in the [dark forward sweep](height/iPad/dark/23-release-5.webp), the observed lens is about 46 pt tall and both Web builds give 37.7 pt. The [light iPhone sweep](height/iPhone/light/23-release-1.webp) is an early regression from about 62.1 to 59.9 pt against an estimated 62.7 pt.

Each file path is relative to the `height` directory. The marked column and two rows are in original image pixels. Subtract the top from the bottom and divide by the display scale. The Web arrays give left, top, width and height in points relative to the same crop. The viewer checks frame identity, scale, elapsed time and horizontal placement against the landing records. When exporting a player it also compares the native files byte for byte. Choose **Check 14 lens heights** and change **Rim guides** to compare each set of edges.

## Other checks and limits

Chromium 161, Firefox 162 and WebKit 27.2 each reproduced 148 selections and 112 change callbacks in each delivery mode. Each passed 66 controlled clock cases, up from 46 with the previous package. All [108 rail trials](edges.json) kept the marker within its travel bounds. The [opaque showcase](showcase.json) matched all 46 prior checkpoints across 29 groups per engine.

The [pointer handoff tests](../../../../../site/scripts/test-contact-overlap.mjs) use browser-generated touch and mouse events on Chromium. They also construct overlapping and separately delayed events for all three engines. A revoked touch can no longer toggle the switch again or take a second step after the mouse acts. See also the [AppKit replay](../../../touch/macos/pending-selection/README.md) for queued checkbox, toggle and stepper edits.

Run both checks from the repository root.

```sh
python3 scripts/review-tab-turns.py evidence/interaction/apple-27/tabs/settling
python3 scripts/review-tab-turns.py evidence/interaction/apple-27/tabs/settling --landings \
  --heights evidence/interaction/apple-27/tabs/settling/height.json
```

These comparisons measure browser geometry on a controlled clock against the pixels of a simulator recording. They do not establish physical touch latency, frame presentation times or matching optical refraction.
