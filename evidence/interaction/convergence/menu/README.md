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

All **84 command comparisons** matched the native selection, callback count and menu visibility. The [study](study/) retains the 28 moving contact paths, environment records and relevant XCTest log lines from the [Apple 27 touch fixture](../../apple-27/README.md#touch-fixture). Each engine replayed seven scenarios on each device in both appearances. These cover disabled and outside releases, fast selection from the trigger and a direction change from a row. The Web rows retain a 44 CSS pixel minimum.

## Fast command return

**The old return finished before the native menu reached its narrowest point.** During the fast slide to Terrain on [iPhone](study/iPhone/light/gesture-18.json) and [iPad](study/iPad/light/gesture-18.json), Layers took 170–178 ms to contract from its widest visible outline. It then took about 100 ms to widen back into the trigger. The revised button menu spends more time on this visible motion. Its final command still runs on release, and the menu relinquishes input immediately.

| Light appearance | Native samples | Native minimum width time | Web minimum width time, before → after | Width mean absolute error | Height mean absolute error |
| --- | ---: | ---: | ---: | ---: | ---: |
| iPhone 17 | 21 | 170 ms | 90 → 174 ms | 22.50 → 8.34 pt | 37.52 → 14.72 pt |
| iPad A16 | 22 | 178 ms | 74 → 161 ms | 24.69 → 6.38 pt | 36.05 → 14.42 pt |

The table uses WebKit 27.2 on macOS 27.3.1. Chromium 161.0.8219.4 and Firefox 162.0.1 agreed to within 0.01 pt and gave the same minimum times. The baseline was `glassloom-0e13aa3f48e8caa2`. Applying just the menu change produced `glassloom-a44745198526953e`, with identical results to the combined build `glassloom-ee23b82b94815bfd`. Both passed all 54 opening reversals, the 360 submenu interruptions below and 84 recorded command comparisons. The [handoff test](../../../../site/scripts/test-menu-handoff.mjs) also reopened each of the six returns at its narrowest point. The size changed by less than 0.1 CSS px and trigger opacity by less than 0.002. All six reduced-motion trials chose Terrain exactly once and skipped the return.

The [measurement script](scan-return.py) applies the first-contraction brightness rule to a larger 310 pt square to include the lower shoulder. The movie has uneven timestamps and no synchronized lift marker. We used the first widest visible frame as the start of the native return, at 86.518 s and 75.625 s respectively. The [samples](return.json) give elapsed milliseconds, width and height. Each change in dimensions within 320 ms counts once. The Web test uses delivered touch positions and intervals, starts at Web dismissal and samples the CSS clip at those offsets, excluding any shadow outside the panel. After the animation ends it uses the resting trigger dimensions. The test finds the narrowest Web frame separately at 1 ms steps.

This calibrates a common curve on two simulator recordings. It does not establish display latency or pixel parity. The iPad still reaches minimum width 17 ms early. The measured height difference includes the Web row minimum. Other anchors, the complete opening trajectory, the held trigger’s scale through handoff, physical touch and Pencil need separate checks. Menus invoked at a point keep their previous timing.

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

For the fast return, use `13742e947` in place of `9b09c6ebb` and run `test-menu-handoff.mjs` on both outputs with the same baseline flag on the first. The packaged test reads the retained samples directly. With the original light recordings, FFmpeg and NumPy installed, regenerate those samples from the repository root.

```sh
python3 evidence/interaction/convergence/menu/scan-return.py \
  target/touch-comparison.ADf2X5/light.mp4 target/touch-comparison.GS0xHF/light.mp4
```
