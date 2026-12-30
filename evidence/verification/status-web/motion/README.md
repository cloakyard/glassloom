# Holding Capture and changing devices

A long press could make the browser ignore Capture in panel mode. The [shared trigger](../../../../ports/web/menu-motion.mjs) raised the button, then tried to open a command menu after 200 ms. That menu was inactive. Releasing the button produced no click. The panel now keeps the lift until release. A touch that starts in one presentation and ends in the other activates neither.

The [public controller](../../../../ports/web/extra.mjs) also lets a host revoke commands when the device changes. Call `extra.invalidateCommands()` on each disconnect, reconnection or replacement, including a replacement with identical capabilities. Pass `false` when focus should move elsewhere. [Lightbox](../../../../site/src/lightbox.ts) does this when changing its sample source. The Web menu closes so that a fresh opening reads the current device. An open panel stays available for further changes. The controller cannot discover an unreported change in application state.

## Input and focus

The [browser recording](results.json) and [previous recording](before.json) use the same commands, fixtures and actions. The previous package had no invalidation method. The host used the new method whenever available.

| Observed outcome | Before | After |
| --- | ---: | ---: |
| Holding Capture for 285 or 550 ms opened the panel on lift | 0/6 | 6/6 |
| Changing presentation under the finger activated neither style | 0/6 | 6/6 |
| A command for the old device ran on its replacement | 15/15 | 0/15 |
| A fresh command ran once on the new device | 15/15 | 15/15 |

In the desktop test, a source change interrupted a held mouse press, held Space, a keyboard selection before Return and a dispatch during focus return. In the last case a focus listener supplied another scanner synchronously. In each browser the next fresh selection imported once. With Capture focused, Return may reopen the menu. It never imports the previously highlighted row. A separate touch sequence disconnected and reconnected a tablet during a held Take Photo.

The [Mac reference](../../status-mac/README.md) supplies the status item, three commands and their enabled flags, the two panel actions and the result of Down. All twelve Web runs exposed one named Capture menu with Take Photo and Add Sketch disabled. Down selected Scan Document. Escape returned focus to Capture. After reopening, Return imported one scan. The named Capture dialog focused Next device, Tab reached Done and each dismissal restored Capture. Next device changed the source without closing the panel. The Mac recording reports window focus with Keyboard Navigation off. Web checks use the browser accessibility snapshot and focused DOM node. They do not measure spoken announcements.

## Motion and placement

The SwiftUI [menu](../../status-mac/motion/swiftui-menu/events.json) and [panel](../../status-mac/motion/swiftui-panel/events.json) recordings both sample a 320 ms mouse hold. Both were visible before mouse release. Web follows in-page button activation. At the held checkpoint both presentations were closed. Both opened at full opacity on release. The desktop menu opened 5 CSS px below its 71 × 24 launcher, compared with 5.5 pt on the Mac. The default Web command menu was 302 × 134 CSS px with 40 px rows. The Mac menu was 129 × 82 pt. The desktop panel used a 13 px arrow gap, compared with 6.5 pt beneath the Mac status item.

On the phone and tablet profiles, a touch tap started the shared 400 ms reveal. The browser's computed opacity crossed 10–90% in 59–67 ms for Scan Document and 132–134 ms for the panel. These are sampled portions of the reveal. The three reduced motion profiles opened both presentations without animation. In Chromium a held touch opened the menu before lift. Dragging to Scan Document previewed that command and selected it once on all three touch profiles, matching the recorded Mac status drag outcome. Desktop drag-through selection, exit curves and physical frame delivery remain separate comparisons.

On the emulated tablet, each browser switched from a tap to a 320 ms mouse hold and back to a tap in the same page. Both presentation styles opened immediately on mouse release and used the 400 ms reveal on the next tap. Each Escape restored Capture. This uses Playwright’s mouse path. A physical trackpad remains untested.

For the lift shape, the [driver](../../../../site/scripts/test-status-motion.mjs) sent a synthetic touch press to the real Capture item. It stepped the browser animation to the [recorded SwiftUI Layers timestamps](../../../interaction/convergence/menu/lift.json) for each presentation. The trigger dimensions matched between menu and panel in all three browsers. The references are the shared touch menu on iPhone 17 and iPad A16 simulators running iOS and iPadOS 27.3 (24C64). Neither mobile reference is a system menu bar. The comparison uses the recorded trigger size and a different on-screen origin.

| SwiftUI reference | Poses per presentation and browser | Mean absolute width error | Mean absolute height error |
| --- | ---: | ---: | ---: |
| iPhone | 44 | 1.22 px | 0.48 px |
| iPad | 43 | 1.11 px | 0.39–0.40 px |

## Panel appearance

| SwiftUI on macOS | WebGPU | WebGL 2 |
| --- | --- | --- |
| ![SwiftUI Capture panel](../../status-mac/swiftui-panel.png) | ![WebGPU Capture panel](webgpu-rest.png) | ![WebGL 2 Capture panel](webgl-rest.png) |

The Web fixture uses 13 px system type and reproduces the [SwiftUI fixture’s](../../../../reference/interaction/StatusReference.swift) 288 × 162 panel, 18 px horizontal padding and 9 px stack spacing. The Next device button measured 95.42–95.44 × 24 CSS px, within 0.1 px of the Mac's 95.5 × 24 pt. Done measured 56 × 24. The leading edges and both vertical positions matched relative to the panel. Touch buttons had 44 px height.

The [hardware replay](faces.json) ran the package's glass surface and two glass buttons in Chromium on the Apple M2 Max using Metal. The 2× crop covers the panel bounds. It excludes the arrow and the trigger. The Web fixture used a uniform dark `#202020` backdrop. The Mac image is an isolated window. The Web panel was brighter, had rounder buttons and showed the Next device focus outline. Mean absolute RGB difference over the full rectangle was 30.88 out of 255, including corners and the focus outline. The grader preserves that observed difference as a regression limit. This comparison leaves optical matching open.

| Renderer | Rest | Held | After release |
| --- | --- | --- | --- |
| WebGPU | ![Rest](webgpu-rest.png) | ![Held](webgpu-held.png) | ![Released](webgpu-released.png) |
| WebGL 2 | ![Rest](webgl-rest.png) | ![Held](webgl-held.png) | ![Released](webgl-released.png) |

Both renderers changed only the Next device face on hold. Its mean absolute change inside the action was 15.69 levels. Releasing it restored the original pixels. The Mac reference supplies the resting state only. These GPU results cover the custom panel. The browser command menu uses its own stylesheet. The opaque interaction runs establish input and state only.

## Repeat

On December 30, 2026, the replay ran headlessly on macOS 27.3.1 (26C91) in Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. Each used a 740 × 520 dark desktop at 2×, light emulated touch at 402 × 874 at 3× and 820 × 1180 at 2×, and a second phone run with Reduce Motion. Playwright routed mouse, keyboard and taps. Held touch, cancellation on a presentation change and touch drag used Chromium's browser input protocol. Hardware touch, system device discovery and assistive speech remain unverified. Independent cross-origin editors still own their [Escape and focus routing](../parent/README.md).

Use the site's Playwright installation and Python with Pillow. Set `WEB` to the extracted `glassloom-web` directory. The archived module is `glassloom-f756fcd0b6ca4471` in preview `6bef35eb91d4`. To record the original failures, use `glassloom-787111effd5d1257` and append `--before` to the Node command.

```sh
python3 evidence/verification/status-web/motion/verify.py
node site/scripts/test-status-motion.mjs "$WEB" > target/status-motion.json
python3 evidence/verification/status-web/motion/verify.py --web target/status-motion.json
```

The default replay samples live animation frames, as in this archive. To check the reveal curve under variable runner load, CI adds `--step-openings` after `"$WEB"`. The [test clock](../../../../site/scripts/inspect/step-opening.mjs) advances the browser animation once per callback and records computed opacity at 17 positions from 0 to 400 ms. Focus, input and dismissal still use browser events. Traces marked `"clock": "animation"` check interpolation only. Use the default command to assess dropped frames and elapsed time.

For live appearance checks use a Mac with hardware support for both APIs. Choose a new destination directory.

```sh
node site/scripts/test-status-motion.mjs "$WEB" --faces target/status-faces
python3 evidence/verification/status-web/motion/verify.py --web target/status-motion.json --faces target/status-faces
```
