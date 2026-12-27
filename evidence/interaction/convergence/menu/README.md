# Touch menu reveal and return

**The menu narrows as it pulls away from a wide trigger.** The previous Web mask stayed at least as wide as the trigger. The new [shared reveal](../../../../ports/web/menu-motion.mjs) compresses the long axis, moving the outside shoulder farther toward the center of the destination. The effect scales down for short travel and disappears on a round icon or point anchor. The rows stay at their final coordinates.

## First contraction

The [SwiftUI fixture](../../../../reference/interaction/TouchTests.swift) ran on iPhone 17 and iPad A16 simulators with iOS and iPadOS 27.3 (24C64), Xcode 27.3, macOS 27.3.1 (26C91). In the light appearance XCTest pressed Layers for 0.1 seconds and slid toward Terrain. Both triggers measured 119 pt wide. The table compares the narrow part of the first drop in the recorded video with the Web clip at its 40 ms contraction keyframe.

| Viewport | Native bounds in points | Original Web width | New Web clip in CSS pixels |
| --- | ---: | ---: | ---: |
| [iPhone, 402 × 874 at 3×](iPhone.png) | 74 × 81.33 | 119 | 71.62–71.64 × 78.58–78.59 |
| [iPad, 820 × 1180 at 2×](iPad.png) | 70.5 × 76.5 | 119 | 71.74 × 77.37 |

The [test](../../../../site/scripts/test-menu-handoff.mjs) reads the original-scale 280 × 280 pt crops. The iPhone crop starts at pixel (228, 570) in the 86.373 s video frame. The iPad crop starts at (610, 692) at 75.512 s. It counts a row or column if more than six points of it have green ≥226. This separates bright glass from the darker striped backdrop. The Web values use the computed CSS inset before shadows. Mirroring to the opposite corner gave the same dimensions. This compares the shape at one phase. The recordings have uneven timestamps and the mask does not measure the composited glass edge.

## Reversals and command delivery

A dismissal now reverses the visible outline even during the first 60 ms. The trigger fades back from its current opacity. The menu closes immediately and command rows stay out of the return animation. The returning decoration is empty, inert and hidden from accessibility.

| Check | Before | After |
| --- | ---: | ---: |
| Close and reopen at nine opening times across three engines and two viewports | 12/54 | 54/54 |
| Reduced motion, immediate reveal and dismissal | 6/6 | 6/6 |

The Web test used synthetic touch activation and paused Web Animations on Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 on macOS 27.3.1. Dismissal began at 8.5, 17, 33.5, 40, 54, 55, 59.25, 90 and 223.5 ms. The old build skipped the first seven returns. The revised clip matched the last opening outline on close, resumed the reveal at the corresponding time during return and kept every measured opacity change at the handoff below 0.0003. The original build was `glassloom-3fd6eacff934d684`.

All **84 command comparisons** matched the native selection, callback count and menu visibility. The [study](study/) retains the 28 moving contact paths, environment records and relevant XCTest log lines from the [Apple 27 touch fixture](../../apple-27/README.md#touch-fixture). Each engine replayed seven scenarios on each device in both appearances. These cover disabled and outside releases, fast selection from the trigger and a direction change from a row. The Web rows retain a 44 CSS pixel minimum. Physical touch, Apple Pencil, actual presentation cadence, held-trigger scale during a rapid handoff, and the full native reveal and return trajectories remain open.

## Reproduce

With the site dependencies and Playwright browsers installed, run from the repository root. Choose a fresh output path for the first command. The handoff test also accepts an extracted preview directory.

```sh
node ports/web/build.mjs target/menu-replay
node site/scripts/test-menu-handoff.mjs target/menu-replay
for engine in chromium firefox webkit
do
  node site/scripts/replay-menu-input.mjs evidence/interaction/convergence/menu/study "$engine"
done
```
