# Touch menu reveal and return

**The menu narrows as it pulls away from a wide trigger.** The previous Web mask stayed at least as wide as the trigger. The new [shared reveal](../../../../ports/web/menu-motion.mjs) compresses the long axis, moving the outside shoulder farther toward the center of the destination. The effect scales down for short travel and disappears on a round icon or point anchor. The rows stay at their final coordinates.

## Pressing before a command appears

A stationary touch over the future Contours row could select it in the first 40 ms of opening Places. The browser delivered a click after the row became visible. The Web menu now consumes that click and keeps keyboard focus where the user moved it. Holding Return after choosing a command no longer reopens the menu.

The [interruption replay](../../../../site/scripts/test-menu-interruptions.mjs) checked Chromium 161, Firefox 162 and WebKit 27.2 on macOS 27.3.1. All 360 interruption cases and 84 command outcomes from the SwiftUI study passed. The browser-routed touch test ran in Chromium at 402 and 820 CSS px with regular and reduced motion. The [native Mac comparison](../../../macos/inspection/menu-reveal/README.md) shows the corresponding press and hold on Metal, including submenus. Physical touch and keyboard handoff remain open.

## Interrupting a press before reveal

The Layers button could snap from 134.47 to 119 CSS px when the browser cancelled a press, capture ended, or the first movement arrived with the final pointer sample. The shared menu trigger now carries its visible scale through the same 40 ms contraction used on release. A fresh press picks up that contraction. Losing window focus still cancels immediately.

The [tap replay](../../../../site/scripts/test-menu-tap.mjs) compared [the previous package](interrupted-before.jsonl) with [the two changed modules](interrupted-after.jsonl) on macOS 27.3.1 (26C91) in Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. It sent touch and pen events to command and toolbar title menus at the two [SwiftUI study](study/) sizes. Press clocks stopped at 45, 93, 158 and 198 ms. Every interruption was followed by a compatibility click. No command ran or menu opened.

| Measured from DOM bounds | Before | After |
| --- | ---: | ---: |
| Largest size change at interruption | 15.470 px | <0.001 px |
| Returning toward rest at 17 ms | 0/288 | 288/288 |
| Largest size change on a fresh press at 17 ms | 0 px | <0.001 px |
| Size change with Reduce Motion, 288 interruptions | 0 px | 0 px |

The ordinary and 520 ms delayed runs produced identical records. After a delay the placement test allows the intersection observer to schedule a frame when the title menu has not moved yet. A wrong initial displacement still fails. The [light and dark replays](../../../../site/scripts/test-menu-handoff.mjs) passed 108 reveal reversals and 48 timed holds. These checks use scripted input. Physical finger and Pencil input, presented frame timing and the exact iOS and iPadOS 27.3 cancellation curves remain unverified.

## Short taps and title menu placement

A stationary tap used to shrink the raised button by as much as 15.47 CSS px on release. A second issue affected a title menu opened by sliding. The dialog followed the changing scale of the button even though its layout position stayed fixed. That moved the whole panel by up to 7.73 CSS px.

The [menu motion code](../../../../ports/web/menu-motion.mjs) now starts the same 40 ms contraction on a short tap as on a slide. The browser click still decides whether to open the menu. A delayed click lets the contraction continue from its current position. A second press before the click picks up the visible scale. Each placement reads the launcher with just that temporary scale removed. Moving the parent by −5 px horizontally and +7 px vertically still moved the title menu by those amounts during contraction.

The [tap test](../../../../site/scripts/test-menu-tap.mjs) ran on macOS 27.3.1 (26C91) with Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1. The 402 × 874 at 3× and 820 × 1180 at 2× viewports follow the [iOS and iPadOS 27.3 SwiftUI study](study/). Each browser used command and title menus at both sizes. These are maximum differences in CSS pixels between DOM rectangles.

| Measurement | [Before](tap-before.jsonl) | [After](tap-after.jsonl) |
| --- | ---: | ---: |
| Change in trigger size on release, 240 taps | 15.470 | <0.001 |
| Change in trigger size at click | 0 | 0 |
| Change in panel position at click versus a resting launch | 0 | 0 |
| Title menu drift during slide, six launches | 7.734 | 0 |
| Presses still contracting at a click inside the first 40 ms | 0/192 | 192/192 |

Synthetic touch presses lasted 45, 93, 158 or 198 ms on a paused animation clock. The click followed release by 0, 8.5, 17, 33.5 or 56 ms on that clock. All late clicks kept the resting size. The extra 240 Reduce Motion cases skipped both animations. In twelve separate browser-routed taps, the test sought the pressure effect to 158 ms at the start of pointer release. With motion enabled the button stayed 134.47 px wide through release in all six runs, up from 119 px on the previous build. The other six stayed at 119 px with Reduce Motion. All twelve opened the menu without invoking a command.

On the revised build, all 84 [SwiftUI command paths](study/) matched the recorded actions, open states and callback counts. All 360 [submenu interruptions](#submenu-interruptions) passed. Both appearances passed the existing reveal and return checks, including 48 timed holds.

The test checks continuity and placement. The existing SwiftUI measurements guide the size and duration of the lift. They do not establish the exact native shape on a stationary release. Composited edges, time to first presentation, physical touch and Pencil remain unverified.

To reproduce the pair, use the two revisions with the same runner and dependencies. The earlier package is `glassloom-066328ab721bf001`. Applying the four menu module changes produced `glassloom-de1b895dd0240b8f`.

```sh
work=$(mktemp -d)
for rev in 728c1cd46 ae9c52696; do
  mkdir "$work/$rev"
  git archive "$rev" LICENSE ports/web shaders/glass.wgsl crates/glassloom/src/calibration.rs |
    tar -x -C "$work/$rev"
  node "$work/$rev/ports/web/build.mjs" "$work/pkg-$rev"
done
node site/scripts/test-menu-tap.mjs "$work/pkg-728c1cd46" --baseline
node site/scripts/test-menu-tap.mjs "$work/pkg-ae9c52696" --baseline
```

### Slow frames during placement checks

On December 29 the previous tap test reported a leak on dismissal during the [packaged browser check](https://github.com/cloakyard/glassloom/actions/runs/52383795408/job/162030748432). The placement test paused the button but let the 400 ms panel reveal run while it waited for animation frames. A 520 ms scheduling delay reproduced the error in Chromium on macOS 27.3.1. The menu had closed and dispatched zero commands. The remaining animation was the opener fading back in as the return surface contracted.

The test now samples both animations at the same time before yielding. It still requires the menu to close without dispatch, a leftover button animation or a return surface after resetting the reveal to zero. Tests for [a completed reveal](#return-from-a-settled-menu) cover the intentional return separately. The normal and [delayed runs](tap-slow-frame.jsonl) produced identical records across Chromium, Firefox and WebKit at both viewport sizes with and without Reduce Motion. This change affects the test clock. Production animation timing stays unchanged.

```sh
node site/scripts/test-menu-tap.mjs "$package" > target/menu-normal.jsonl
node site/scripts/test-menu-tap.mjs "$package" --slow-frame > target/menu-delayed.jsonl
cmp target/menu-normal.jsonl target/menu-delayed.jsonl
```

## Switching between open commands

Opening Layers while View was still open exposed a second jump. The browser delivered the touch release correctly, then clicking Layers dismissed View and cancelled the new button’s contraction. The shared panel now retires View while preserving the current scale and remaining time on Layers. It can skip constructing a return surface that the incoming menu would immediately replace.

The [extended tap test](../../../../site/scripts/test-menu-tap.mjs) opened View programmatically and routed a touch to Layers in each of the same three browsers and both viewport sizes on macOS 27.3.1. It advanced pressure to 158 ms and paused the release at 0 ms to isolate the change at click. In all six animated switches the button [previously shrank](sibling-before.jsonl) from 134.47 to 119 CSS px. [All six now retain their width](sibling-after.jsonl) through the click. The six Reduce Motion switches stayed at 119 px. Each tap closed View, opened Layers and invoked no command. Physical timing, stylus input and matching SwiftUI switches remain unverified.

The combined package `glassloom-8ea27363203d77e8` also passed all 84 recorded SwiftUI outcome comparisons, 360 submenu interruptions, the light and dark reveal checks and the command ownership tests.

To reproduce, repeat the package build above using `2b4175669` and `f9799ef70`. Run the test with `--baseline` only for the earlier package. The records retain the `sibling` result and environment from each output line. Earlier builds in the preceding comparison need `--baseline` because both predate this correction.

## Held trigger and slide

**A slide could shrink the button by 16.67 CSS px in a single frame.** The press previously ended just before the panel was positioned. The opener now carries its visible scale into the first 40 ms of the reveal. It still anchors the panel at its resting bounds. A stationary hold starts the reveal after 200 ms, down from 260 ms.

The [SwiftUI touch study](study/) recorded Layers on iPhone 17 and iPad A16 simulators with iOS and iPadOS 27.3 (24C64). In light appearance the wide trigger reached most of its lift around 120 ms. The first frame more than 2 pt narrower than the peak appeared 206–236 ms after the first visible red touch marker. A single pressure curve and hold time serve both sizes.

| Trigger | Native frames | Mean absolute width error | Mean absolute height error |
| --- | ---: | ---: | ---: |
| iPhone 17 | 44 | 2.26 → 1.37 pt | 0.76 → 0.53 pt |
| iPad A16 | 43 | 2.88 → 1.24 pt | 1.07 → 0.40 pt |

The [scanner](scan-lift.py) uses the brightness rule below in a 200 × 130 pt crop centered on the button. The [samples](lift.json) retain distinct presentation timestamps through 200 ms from the red marker on gestures 5, 7, 8 and 18. Each row gives elapsed milliseconds, width and height. Repeated dimensions at different times count because they measure how long the button stays raised. The [browser test](../../../../site/scripts/test-menu-handoff.mjs) steps the painted button bounds at those offsets. The table uses WebKit 27.2 on macOS 27.3.1. Chromium 161.0.8219.4 and Firefox 162.0.1 agreed within 0.01 pt. Only the menu module changed between `glassloom-8bb8b2bd99fa8b2d` and `glassloom-2a0e60a1fa187040`.

The test started a slide at 45, 93, 158 and 198 ms with synthetic touch and pen input. Across 48 trials, the largest dimension change at the handoff fell from 16.67 to under 0.02 CSS px. All 48 buttons were still settling at 20 ms and reached resting width by 40 ms. All 48 Reduce Motion trials skipped both animations. The 84 command comparisons, 360 submenu interruptions, 54 reversals and 102 re-grips also passed.

The red marker and native rim share a movie clock. The Web comparison uses paused animation times and the transformed button rectangle. The [timer replay](#releasing-during-the-reveal) below checks a delayed hold separately. Native input latency, composited edges during overlap and physical touch or Pencil remain open.

### Releasing during the reveal

**Lifting a finger while the button was still fading could shrink it by 16.07 CSS px at once.** The previous handoff kept the size continuous when the menu opened, but ending the contact cancelled both the press and the remaining lift. The [menu](../../../../ports/web/menu-motion.mjs) now finishes the 40 ms contraction itself. It still checks the button’s resting bounds at release. If the host moves the button during that overlap, the menu closes without a command.

The [replay](../../../../site/scripts/test-menu-handoff.mjs) starts a slide after a 175 ms press and releases 0, 8.5, 17 or 33.5 ms into the reveal. The largest size jump dropped from 16.07 to zero across 96 releases. In every case the trigger kept its opacity and the menu stayed open without activating a row. Moving the parent by 3 px invalidated all 12 separate releases. The 84 SwiftUI command comparisons and 360 submenu interruption checks passed.

The same response now lifts the button by up to 13% over the first 150 ms of a 200 ms hold. The ramp has equal acceleration and deceleration phases. The [recorded results](holds.json) compare `glassloom-92b4eda1a504fc45` with `glassloom-6638ab758aa5e19f`. Only the menu module changed. The table gives WebKit mean absolute errors in points against 177 SwiftUI outlines on the iPhone 17 and iPad A16 simulators running 27.3. We used all four sets for calibration.

| Trigger | Poses | Width before → after | Height before → after |
| --- | ---: | ---: | ---: |
| iPhone, light | 44 | 1.369 → 1.221 | 0.526 → 0.478 |
| iPhone, dark | 42 | 1.153 → 1.151 | 0.438 → 0.420 |
| iPad, light | 43 | 1.244 → 1.114 | 0.401 → 0.395 |
| iPad, dark | 48 | 1.946 → 1.829 | 1.169 → 1.153 |

The smallest changes are below one display pixel. The dark iPad height still misses the earlier 0.86 pt result. Gesture 8 already shows lift on the first red frame and contributes 15 poses averaging 2.46 pt of height error.

With `--timed`, synthetic touch and pen presses waited for the actual menu timer on macOS 27.3.1 in Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. The 24 ordinary holds opened in 201.0–203.9 ms. A 110 ms task across the deadline delayed the other 24 openings to 236.0–239.1 ms, 1–2 ms after the task cleared. In all eight delayed WebKit cases the old trigger measured only 119.00–119.36 px at the handoff. A finished press now passes its known endpoint into the fade. All 48 triggers measured 134.47 px at opening and kept that width on immediate release.

In the saved runs, `blocked` gives the start and end of the long task and `elapsed` measures the first observed open state, in milliseconds from the press. `lifted` and `jump` report the button width and change at release in CSS pixels. These are DOM measurements. The first visible frame and the overlap of the two glass edges still need a display capture.

### Presses on hidden commands

During a touch reveal the mask can expose a button while its label is still transparent. An overflowing menu allows native scrolling and click delivery. A tap in this interval could select the button when its delayed click arrived, even after the finger lifted. A mouse press during the same interval could do the same.

The [menu handler](../../../../ports/web/menu-motion.mjs) disarms these presses while preserving scrolling. A fresh press on visible ink remains actionable. The [browser test](../../../../site/scripts/test-action-consumer.mjs) reproduced the delayed click in Chromium 161, WebKit 27.2 and Firefox 162 on macOS 27.3.1. The revision passed in all three engines with 360 px pointer and touch layouts, 820 px touch, and reduced motion at 820 px. A Chromium touch stream also scrolled 99 px and activated a fresh tap. The tests use emulation. Device timing and physical input remain open.

## Dark mode holds and turns

**The trigger follows the recorded width more closely in dark mode. The iPad height error increased on all four holds.** We replayed the dark [iPhone 17](study/iPhone/dark/conditions.json) and [iPad A16](study/iPad/dark/conditions.json) simulator movies from the same SwiftUI study on iOS and iPadOS 27.3. The browser used synthetic touch, a matching viewport and scale, dark color scheme and the same Layers button dimensions. The table gives mean absolute error against the recorded outline in points.

| Trigger | Poses through 200 ms | Width error | Height error |
| --- | ---: | ---: | ---: |
| iPhone 17 | 42 | 2.68 → 1.15 | 0.71 → 0.44 |
| iPad A16 | 48 | 2.29 → 1.95 | 0.86 → 1.17 |

The [eighth iPad contact](study/iPad/dark/gesture-8.json) already showed a raised 119.5 × 52.5 pt button on the first red frame. It narrowed after 183 ms. The seven other holds narrowed after 219–238 ms. This early case contributes 15 poses and averages 4.49 pt of width error and 2.49 pt of height error. The other 33 tablet poses average 0.79 and 0.57 pt respectively. The table includes every case.

These results compare `glassloom-8bb8b2bd99fa8b2d` with `glassloom-7bc8dc7574fb4452` in WebKit 27.2 on macOS 27.3.1. Chromium 161.0.8219.4 and Firefox 162.0.1 agreed within 0.01 pt. The maximum jump fell from 16.67 to under 0.02 CSS px across 48 dark touch and pen handoffs. All 48 reduced-motion trials skipped both animations. At the first narrow point on gesture 18, the iPhone outline measured 77.33 × 87.33 pt against a Web clip of 71.62 × 78.58 CSS px. The iPad measured 73 × 78.5 pt against 71.74 × 77.37 CSS px. These checks compare geometry. They leave color, shadows and overlap ungraded.

### Timing the return from the end of contact

The [SwiftUI fixture](../../../../reference/interaction/TouchApp.swift) paints a red marker on press, green on movement and blue on release or cancellation. All eight [recorded transitions](dark/markers.json) ended in a confirmed release. The red-to-blue interval differed from app delivery by less than 10 ms on every path. The first blue frame and the widest frame coincide on settled returns. On fast slides, the menu continues widening for another 10–27 ms after blue.

The [browser replay](../../../../site/scripts/test-menu-handoff.mjs) now compares both starting points on the same set of return frames. Each pair gives mean absolute width and height errors in points on WebKit. The native pinch times start at blue. Web timing starts at dismissal.

| Fast slide | Poses | Blue to peak | Native / Web pinch | Errors from peak | Errors from blue |
| --- | ---: | ---: | ---: | ---: | ---: |
| iPhone, light | 21 | 10 ms | 180 / 178 ms | 5.59 / 4.76 | 7.12 / 9.43 |
| iPad, light | 22 | 12 ms | 190 / 170 ms | 4.35 / 4.39 | 7.92 / 6.16 |
| iPhone, dark | 20 | 10 ms | 195 / 180 ms | 5.00 / 6.53 | 8.74 / 12.03 |
| iPad, dark | 21 | 27 ms | 180 / 170 ms | 11.86 / 15.44 | 4.00 / 3.53 |

On the dark tablet the Web pinch appears 17 ms late when aligned to peak width and 10 ms early when aligned to blue. Repeat with app presentation timestamps before changing the spring. Blue marks a visible response to delivery and can trail the input event. On the settled dark returns the native minima were 187 and 188 ms against 189 ms on Web. Mean width and height errors were 6.38 and 7.70 pt across 20 phone poses and 3.37 and 7.35 pt across 19 tablet poses.

### Inspect the dark outlines

The [scanner](../../../../scripts/check-menu-dark.py) retains 436 [timestamped](dark/frames.json) 310 pt square masks. The crops start at pixels (202, 570) and (594, 692). A green cutoff alone lost up to 8 pt of the dim returning shoulder when the threshold changed. The stored masks instead use weighted RGB values of at least 62, 63 and 64 on a 0–255 scale, with weights 0.21, 0.72 and 0.07. The [samples](dark/samples.json) use 63 and require more than 6 pt of coverage per row or column. Changing the cutoff by one altered dimensions by at most 0.5 pt across 435 frames. The remaining iPad width varied by 1.5 pt at 49 ms in gesture 18.

The masks run left to right in four columns. The scanner retains distinct presentation times through the first 200 ms or until contraction exceeds 2 pt, whichever comes first. It reports the narrowest sampled width through 300 ms. Return samples use the same rule as the light study below. For a fresh extraction from these two pairs of recordings, pass `--capture PHONE_DARK TABLET_DARK PHONE_LIGHT TABLET_LIGHT --output NEW_DIRECTORY` to the scanner. The seek offsets belong to these movies.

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

The [measurement script](scan-return.py) applies the first-contraction brightness rule to a larger 310 pt square to include the lower shoulder. The movie has uneven timestamps. We used the first widest visible frame as the start of the native return, at 86.518 s and 75.625 s respectively. The [samples](return.json) give elapsed milliseconds, width and height. Each change in dimensions within 320 ms counts once. The Web test uses delivered touch positions and intervals, starts at Web dismissal and samples the CSS clip at those offsets, excluding any shadow outside the panel. After the animation ends it uses the resting trigger dimensions. The test finds the narrowest Web frame separately at 1 ms steps.

At this checkpoint the iPad reached minimum width 17 ms early. The measured height difference includes the Web row minimum.

### Return from a settled menu

**The drop stays taller on the way back.** Simply reversing the opening squeezed the returning drop too soon. The shared button return now lets the far edge trail the near corner and reduces the pinch on long triggers. Short movements build up less stretch. The timing curve spends less time on the nearly stationary end of the opening. Taking hold again follows the same outline forward. Round buttons keep the original outline and point anchors keep the original timing.

We adjusted the response against the two fast slides above, then checked a different command without further tuning. XCTest slid up from Relief to Contours in an already open Layers menu on the same [iPhone](study/iPhone/light/gesture-17.json) and [iPad](study/iPad/light/gesture-17.json). The [second set of measurements](settled.json) starts at the last full-width frame before the first contraction of more than 2 pt, at 82.218 s and 71.180 s. The Web test finishes the opening before replaying the delivered row contacts. Both paths use the same sampling and threshold rules as the fast return.

| Light appearance | Poses | SwiftUI pinch | Web pinch, before → after | Width mean absolute error | Height mean absolute error |
| --- | ---: | ---: | ---: | ---: | ---: |
| iPhone 17, fast slide | 21 | 170 ms | 174 → 178 ms | 8.34 → 5.59 pt | 14.72 → 4.76 pt |
| iPad A16, fast slide | 22 | 178 ms | 161 → 170 ms | 6.38 → 4.35 pt | 14.42 → 4.39 pt |
| iPhone 17, settled | 22 | 200 ms | 209 → 189 ms | 18.52 → 3.98 pt | 10.81 → 4.43 pt |
| iPad A16, settled | 24 | 182 ms | 209 → 189 ms | 20.95 → 6.54 pt | 16.15 → 7.36 pt |

Across all 89 poses WebKit 27.2 mean error fell from 13.77 to 5.14 pt in width and from 14.07 to 5.29 pt in height. Both iPhone timing differences increased, by 4 ms for the fast slide and 2 ms for the settled menu in absolute terms. The largest timing difference across both devices fell from 27 to 11 ms when aligned to peak width. The [blue marker comparison](#timing-the-return-from-the-end-of-contact) uses a separate origin.

Only `menu-motion.mjs` changed between `glassloom-ee23b82b94815bfd` and `glassloom-896af32bd63a66e8`. Chromium 161.0.8219.4 and Firefox 162.0.1 on macOS 27.3.1 agreed with WebKit within 0.01 pt and 1 ms. All 12 re-grips at minimum width passed. The test also reversed five times in succession at each of three anchors per viewport and engine. The 90 handoffs changed neither measured dimension by more than 0.001 CSS px. The two mirrored oblong buttons gave the same return shape. A square trigger kept its opening dimensions at the same phase of the return. All 54 earlier reversals, 360 submenu interruptions and 84 command comparisons passed. Both commands ran exactly once without a transition in all six reduced-motion trials.

The comparison still uses the Web clip and the native outer contour. Composited glass edges, display latency, the complete opening trajectory, physical touch and Pencil need separate checks.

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
python3 scripts/check-menu-dark.py
node site/scripts/test-menu-handoff.mjs target/menu-replay --timed
node site/scripts/test-menu-handoff.mjs target/menu-replay --dark --timed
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

For the first fast return timing change, use `13742e947` in place of `9b09c6ebb`. For the return shape and settled comparison, use `1763637f9`. For the held trigger and slide, use `8d6cb71b9`. For early releases and timed holds, use `4f1962e72`. Run `test-menu-handoff.mjs` on both outputs with the same baseline flag on the first. The packaged test reads the retained samples directly. With the original light recordings, FFmpeg and NumPy installed, regenerate those samples from the repository root.

```sh
python3 evidence/interaction/convergence/menu/scan-lift.py \
  target/touch-comparison.ADf2X5/light.mp4 target/touch-comparison.GS0xHF/light.mp4
python3 evidence/interaction/convergence/menu/scan-return.py \
  target/touch-comparison.ADf2X5/light.mp4 target/touch-comparison.GS0xHF/light.mp4
python3 evidence/interaction/convergence/menu/scan-return.py --settled \
  target/touch-comparison.ADf2X5/light.mp4 target/touch-comparison.GS0xHF/light.mp4
```
