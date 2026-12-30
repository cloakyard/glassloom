# Touch cadence on a shared Web surface

The glass button drew only on alternate steps during a touch. The slider, switch and segmented picker often submitted the previous position or shape. A drag from a quiet hold exposed a second ordering problem on the stepped slider. The range emitted an input event before the thumb had scheduled its stretch.

The controls now queue the first optical update after scheduling the motion step. The surface follows the next requested step even when the first timestamp matches touch-down and lift is still zero. The stepped slider schedules its shape before the range change can trigger a draw. A stationary hold needs no timer.

## Observations

A tick passes if a draw uses the control's final inline styles for that tick. Each entry shows the baseline at `f6ce50aee` (package `glassloom-7428a11129658193`) followed by `glassloom-f187e78f1b108bb0`. All four combinations of renderer and clock produced the same counts. Repeating this test with `glassloom-9aba795972f1d166` after the [WebGL startup change](../search-mobile/startup/README.md#webgl-2-startup-calls) reproduced every count. The Search update (`glassloom-9073601a6dee7105`) passed all 284 again. A [separate test](../search-web/README.md#press-and-release-before-a-click) adds 64 checks for Search on phone and tablet.

| Control | Press, 8 ticks | Drag, 5 ticks | Release, 6 ticks |
| --- | ---: | ---: | ---: |
| Button | 4 → 8 | — | 3 → 6 |
| Stepped slider | 0 → 8 | 0 → 5 | 0 → 6 |
| Switch | 0 → 8 | 0 → 5 | 0 → 6 |
| Segmented picker | 0 → 8 | 0 → 5 | 0 → 6 |

On the baseline, seven of the eight press ticks for each sliding control did draw, but the control updated after submission in all seven. The stepped slider submitted on every drag tick and was late on all five. Each control also used an extra tick to finish drawing after the hold and release had settled. The updated build passed all 284 sampled movement ticks and submitted nothing on the first tick after each settle.

## Reproduction and limits

Run `node --test site/scripts/test-control-cadence.mjs` with the site's Playwright dependencies and Chromium installed. The [test](../../../../site/scripts/test-control-cadence.mjs) uses the player layout with a shared live surface and a two-choice picker. The ordinary inspection fixture defers painting until a checkpoint, which can conceal ordering defects.

The run used macOS 27.3.1, Chromium 161.0.8219.4, software WebGPU and WebGL 2, a 390 × 520 CSS pixel viewport at 1×, light appearance and synthetic touch pointer events. The glass surface renders at 0.25 pixels per CSS pixel to limit software shading cost. A controlled clock delivers animation callbacks at 60 and 120 Hz. Each sequence includes a zero-time sample, the first eight press ticks, a 1.5 s jump to a settled hold, then five horizontal moves for the sliding controls. After another settle, it samples six release ticks and jumps to rest.

The probe records WebGPU queue submissions or the presence of WebGL draw calls. It compares the face and parent inline styles at first submission with their values at the end of that tick. Physical display timing, raster fidelity, simultaneous contacts, real device latency and a like-for-like SwiftUI performance comparison remain unverified by this test.

## Hardware re-grip audit

Run the software test above, or use `node site/scripts/test-control-cadence.mjs --hardware`
on a machine with Chromium WebGPU and WebGL 2 hardware support. The
hardware run checks the adapter or ANGLE renderer and canvas dimensions.
It fails if Chromium uses software rendering.

The test adds a navigation button alongside the standalone button,
stepped slider, switch and segmented picker. After six release frames,
press the moving control again, skip an intervening frame, then cancel
the second contact. A changed inline state must reach the first draw on
that tick. At rest no draws or pending callbacks are allowed.

On `glassloom-ee23b82b94815bfd`, Chromium 161.0.8219.4 on macOS 27.3.1
used Apple Metal 3 WebGPU and ANGLE Metal on an M2 Max. Both renderers
ran at 402 × 874 CSS px at 3× and 820 × 1180 at 2×. Each ran in light
and dark appearance at simulated 60 and 120 Hz.

| Active ticks per configuration | Press | Drag | Release | Re-grip and cancel |
| --- | ---: | ---: | ---: | ---: |
| Standalone button | 8 | — | 6 | 5 |
| Navigation button | 8 | — | 6 | 5 |
| Slider | 8 | 5 | 6 | 4 |
| Switch | 8 | 5 | 6 | 5 |
| Segmented picker | 8 | 5 | 6 | 5 |

All 109 active ticks per configuration passed, 1,744 in total. The
slider had already restored its thumb at the fifth interruption tick.
All 80 final idle checks stayed quiet. The software run also passed
at both rates and on both renderers. These tests check scheduling and
style freshness at submission. They cannot establish display frame
rate, input latency or optical agreement with SwiftUI.

## Changing input on a moving button

A mouse press used to flatten a returning touch face in one frame. A pen could pick up the slower tint spring even after the glass had landed. The [button controller](../../../../ports/web/button.mjs) now lets an unscaled input finish the old return. When the new input also grows the face, it carries over the scale and its velocity at the input timestamp. A separate spring is needed only if the new scale and tint diverge. Hit bounds remain fixed.

On macOS 27.3.1 the [browser test](../../../../site/scripts/test-button-handoff.mjs) held the face for 150 ms, then caught it at release or 48, 100 or 184 ms later. Synthetic inputs covered touch, pen, mouse and Space on buttons, navigation and custom scales, plus pointer changes on links and a label resizing from 132 to 196 px. The baseline is `63a901306`.

| Browser | Jumps over 0.01 CSS px in 108 trials | Largest width step in CSS px |
| --- | ---: | ---: |
| Chromium 161.0.8219.4 | 78 → 0 | 17.225 → 0 |
| Firefox 162.0.1 | 78 → 0 | 17.217 → 0 |
| WebKit 27.2 | 78 → 0 | 17.225 → 0 |

At the turn the largest change in estimated speed fell from 235.44 to under 0.036 CSS px/s. The test takes one-sided differences of the unrounded scale over 0.001 ms, multiplied by the layout width. Both pressure properties stayed continuous. The same inputs with Reduce Motion changed feedback immediately with no zoom. Skipping every paint before the handoff produced the identical subsequent scale and tint samples in both modes. Each trial ends with no callbacks pending.

On `glassloom-a76b965ed64a379d` the [hardware check](../../../../site/scripts/test-control-cadence.mjs) above includes six extra changes of input per button type and three selection handoff steps each for the picker and switch. Across 16 configurations the first draw used the current styles on all 2,032 active steps. All 80 final idle steps stayed quiet. The browser used Apple Metal 3 and ANGLE Metal on an M2 Max. Rates are simulated. Submissions do not measure presentation latency.

For the ordinary touch path, the [brief tap replay](../../apple-27/buttons/retaps/brief/README.md) still matched all 1,028 queued WebKit samples to their immediate counterparts. Against iOS and iPadOS 27.3 the combined mean absolute width error was 0.870 pt. For second and third presses alone it was 3.254 pt, with a 95th percentile of 11.682 pt. The new mixed-input test checks continuity. There is no corresponding SwiftUI mixed-input recording or physical Pencil test.

Run from the project root with the site's browser dependencies installed.

```sh
node site/scripts/test-button-handoff.mjs
node site/scripts/test-control-cadence.mjs --hardware
node site/scripts/replay-button-input.mjs --retaps evidence/interaction/apple-27/buttons/retaps/brief
```

To measure an older checkout, pass the path to its `ports/web` directory followed by `--measure` to the first script. This reports jumps without applying the new continuity threshold.
