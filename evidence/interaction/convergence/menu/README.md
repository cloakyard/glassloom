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

## Submenu interruptions

**A held press could invoke the wrong command after a keyboard handoff.** Holding Terrain, pressing Down to focus Relief and lifting still ran Terrain. A second failure occurred when an arrow opened Layers while More was held. The old contact saw the submenu rows replace the parent rows and dismissed the new menu.

The shared menu now releases the old contact before the keyboard or a replacement branch takes over. It clears the preview and pressure and consumes a delayed pointer click. Moving a trigger or mirroring the menu during a press also invalidates that release. A fresh press can still choose a command.

The [overflow test](../../../../site/scripts/test-menu-interruptions.mjs) used the packaged toolbar and More menu on macOS 27.3.1 with Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. It ran at 402 × 874 and 820 × 1180 CSS px with both layout directions and both Reduce Motion settings. The original module was `glassloom-c7d326642df4b8ab`. Only `menu-motion.mjs` changed in `glassloom-dfeee27c1ba173b7`.

| Scenario | Before | After |
| --- | ---: | ---: |
| Open a keyboard submenu while More is held, then reverse immediately | 0/48 | 48/48 |
| Move keyboard focus while Terrain is held, then lift | 0/48 | 48/48 |
| Mirror the menu without moving its frame | 0/48 | 48/48 |
| Move the trigger 3 px during a tap | 0/48 | 48/48 |
| Widen the toolbar to remove More, narrow it again and reopen | 0/48 | 48/48 |
| Reverse the slide twice and release over Relief | 48/48 | 48/48 |
| Cancel, press again during return and lose pointer capture | 48/48 | 48/48 |
| Add the pen barrel button, then repeat with capture loss | 24/24 | 24/24 |
| **Total** | **120/360** | **360/360** |

These are synthetic touch and pen Pointer Events, keyboard events and delayed compatibility clicks. The test advances the trigger pressure animation to 175 ms when enabled and finishes the reveal before sampling row targets. It assesses command delivery, focus and cleanup. Physical touch, Apple Pencil, native submenu timing and the displayed motion during interruption remain open. A separate replay of the 28 recorded SwiftUI touch paths still matched all 84 command outcomes across the three engines.

## Reproduce

With the site dependencies and Playwright browsers installed, run from the repository root. Choose a fresh output path for the first command. The handoff test also accepts an extracted preview directory.

```sh
node ports/web/build.mjs target/menu-replay
node site/scripts/test-menu-handoff.mjs target/menu-replay
node site/scripts/test-menu-interruptions.mjs target/menu-replay
for engine in chromium firefox webkit
do
  node site/scripts/replay-menu-input.mjs evidence/interaction/convergence/menu/study "$engine"
done
```

To isolate the submenu change, use the reference revision for both builds and substitute the current menu module in the second. The baseline flag counts known failures without stopping at the first browser.

```sh
work=$(mktemp -d)
mkdir "$work/source"
git archive 9b09c6ebb LICENSE ports/web shaders/glass.wgsl crates/glassloom/src/calibration.rs |
  tar -x -C "$work/source"
node "$work/source/ports/web/build.mjs" "$work/before"
cp ports/web/menu-motion.mjs "$work/source/ports/web/menu-motion.mjs"
node "$work/source/ports/web/build.mjs" "$work/after"
node site/scripts/test-menu-interruptions.mjs "$work/before" --baseline
node site/scripts/test-menu-interruptions.mjs "$work/after"
```
